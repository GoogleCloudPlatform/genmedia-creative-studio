# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""HTTP-layer security helpers shared by the ASGI app (gmcs-0lo).

Pure, framework-light helpers so the behavior can be unit-tested without
booting the whole Mesop app:

- HSTS: emitted only for deployed (non-local) environments over a real host.
- Correlation IDs: one identifier per HTTP request for log traceability.
- Public error bodies: generic in deployed environments, detailed only in
  local development.
- Host allowlist: which hostnames the app may be served as, and whether a
  proxy-supplied X-Forwarded-Host may replace the Host header.
"""

import re
import traceback
import uuid
from contextvars import ContextVar
from urllib.parse import urlparse

from common.identity import LOCAL_APP_ENVS

HSTS_HEADER = "Strict-Transport-Security"
HSTS_VALUE = "max-age=31536000; includeSubDomains"

# Browsers cache HSTS per host; sending it for localhost would force HTTPS on
# local HTTP testing for a year.
_LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1", "[::1]"}

CORRELATION_ID_HEADER = "X-Correlation-ID"
GENERIC_ERROR_MESSAGE = "An unexpected error occurred"

# Accept only a conservative token for a client-supplied correlation id. The id
# is echoed in a response header and written to logs, so anything else (CR/LF,
# spaces, very long values) is discarded and replaced with a fresh UUID.
_CORRELATION_ID_RE = re.compile(r"[A-Za-z0-9._\-]{1,64}")

correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")


def should_send_hsts(app_env: str | None, hostname: str | None) -> bool:
    """Return True when the HSTS header should be added to a response."""
    if (app_env or "") in LOCAL_APP_ENVS:
        return False
    return (hostname or "").lower() not in _LOCAL_HOSTNAMES


def resolve_correlation_id(incoming: str | None) -> str:
    """Return the incoming correlation id if well-formed, else a new UUID4."""
    if incoming and _CORRELATION_ID_RE.fullmatch(incoming):
        return incoming
    return str(uuid.uuid4())


def get_correlation_id() -> str:
    """Return the correlation id of the request being handled ("-" if none)."""
    return correlation_id_var.get()


def public_error_body(
    exc: BaseException, app_env: str | None, correlation_id: str,
) -> dict[str, str]:
    """Build the JSON body for an unhandled server error.

    Deployed environments get a generic message plus the correlation id (so the
    user can quote it and an operator can find the log line). Local development
    additionally gets the exception text and stack trace.
    """
    body = {"error": GENERIC_ERROR_MESSAGE, "correlation_id": correlation_id}
    if (app_env or "") in LOCAL_APP_ENVS:
        body["detail"] = f"{type(exc).__name__}: {exc}"
        body["traceback"] = "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__),
        )
    return body


# A Host / X-Forwarded-Host value: one DNS name or bracketed IPv6 literal with an
# optional numeric port. Comma lists, userinfo, paths and whitespace never match.
_HOST_VALUE_RE = re.compile(
    r"(?P<name>[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|\[[0-9A-Fa-f:.]+\])"
    r"(?::[0-9]{1,5})?",
)


def hostname_of(host_value: str | None) -> str | None:
    """Return the lowercased hostname of a Host header value, or None if malformed."""
    match = _HOST_VALUE_RE.fullmatch(host_value or "")
    return match.group("name").lower() if match else None


def resolve_allowed_hosts(
    configured: tuple[str, ...] | list[str],
    api_base_url: str | None,
    app_env: str | None,
) -> frozenset[str] | None:
    """Return the hostnames the app may be served as, or None for "any host".

    ``configured`` (``ALLOWED_HOSTS``) wins when set. Otherwise deployed
    environments fall back to the ``API_BASE_URL`` host. ``None`` is returned only
    when nothing is configured and nothing can be derived (always the case in
    local development, where TestClient, Cloud Shell and other dev hosts must
    keep working). ``None`` accepts any Host but never honors X-Forwarded-Host,
    so a client can still not choose the Host that Mesop's CSRF check sees.
    Wildcard entries are ignored: the allowlist only matches literal hostnames.
    """
    hosts = {h.strip().lower() for h in configured if h.strip() and "*" not in h}
    if not hosts and (app_env or "") not in LOCAL_APP_ENVS:
        api_host = urlparse(api_base_url or "").hostname
        if api_host and api_host not in _LOCAL_HOSTNAMES:
            hosts.add(api_host.lower())
    if not hosts:
        return None
    # Loopback stays reachable for in-container probes and local tooling; a
    # browser cannot be made to send these to a remote deployment.
    return frozenset(hosts | {"localhost", "127.0.0.1", "[::1]"})


def effective_host(
    host: str | None,
    forwarded_hosts: list[str],
    allowed: frozenset[str] | None,
) -> str | None:
    """Return the Host value the app should see, or None to reject the request.

    X-Forwarded-Host replaces Host only when exactly one value is present and its
    hostname is in ``allowed``; any other forwarded value is ignored. With an
    allowlist, the resulting host must itself be allowed.
    """
    if allowed is not None and len(forwarded_hosts) == 1:
        forwarded = forwarded_hosts[0].strip()
        if hostname_of(forwarded) in allowed:
            return forwarded
    if allowed is None:
        return host or ""
    return host if hostname_of(host) in allowed else None


SVG_SANDBOX_CSP = "default-src 'none'; sandbox"
NOSNIFF_HEADER = "X-Content-Type-Options"
NOSNIFF_VALUE = "nosniff"

_ACTIVE_DOC_MIMES = frozenset(
    {
        "image/svg+xml",
        "application/xml",
        "text/xml",
        "text/html",
        "application/xhtml+xml",
    },
)
_ACTIVE_DOC_EXTS = (".svg", ".svgz", ".xml", ".xhtml", ".html", ".htm")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def is_svg_or_active_document(content_type: str | None, object_path: str) -> bool:
    """Return True when a proxied media object is SVG/XML/HTML active content."""
    norm_mime = (content_type or "").split(";", 1)[0].strip().lower()
    if "svg" in norm_mime or norm_mime in _ACTIVE_DOC_MIMES:
        return True
    clean_path = (object_path or "").split("?", 1)[0].strip().lower()
    return clean_path.endswith(_ACTIVE_DOC_EXTS)


def safe_attachment_filename(object_path: str, default: str = "download.svg") -> str:
    """Sanitize a GCS object path into a safe ASCII Content-Disposition filename."""
    clean_path = (object_path or "").split("?", 1)[0]
    base = clean_path.rsplit("/", 1)[-1].lstrip(".")
    safe = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return safe[:128] if safe else default


def build_media_proxy_headers(
    content_type: str | None,
    object_path: str,
) -> tuple[str | None, dict[str, str]]:
    """Build hardened response headers and media_type for ``/media`` proxy objects.

    Always sets ``X-Content-Type-Options: nosniff``. For SVG/XML/HTML objects
    (matched by either Content-Type or file extension), enforces a sandboxed
    ``Content-Security-Policy: default-src 'none'; sandbox`` and forces
    ``Content-Disposition: attachment`` so untrusted vector markup cannot execute
    script on the application origin.
    """
    headers: dict[str, str] = {
        "Cache-Control": "public, max-age=3600",
        NOSNIFF_HEADER: NOSNIFF_VALUE,
    }
    effective_media_type = content_type
    if is_svg_or_active_document(content_type, object_path):
        headers["Content-Security-Policy"] = SVG_SANDBOX_CSP
        filename = safe_attachment_filename(object_path)
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        clean_path = (object_path or "").split("?", 1)[0].strip().lower()
        if clean_path.endswith((".svg", ".svgz")):
            effective_media_type = "image/svg+xml"
    return effective_media_type, headers

