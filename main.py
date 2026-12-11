# Copyright 2024 Google LLC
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
"""Main Mesop App."""

import datetime
import inspect
import os
import uuid

try:
    import urllib3.contrib.pyopenssl

    urllib3.contrib.pyopenssl.extract_from_urllib3()
except (ImportError, AttributeError):
    pass

try:
    import OpenSSL.SSL

    for _attr_name in dir(OpenSSL.SSL.Context):
        _attr = getattr(OpenSSL.SSL.Context, _attr_name)
        if callable(_attr) and not _attr_name.startswith("__"):

            def _make_wrapper(orig_func):
                def _wrapper(*args, **kwargs):
                    try:
                        return orig_func(*args, **kwargs)
                    except ValueError as e:
                        if "already been used" in str(e):
                            return None
                        raise

                return _wrapper

            setattr(OpenSSL.SSL.Context, _attr_name, _make_wrapper(_attr))
except (ImportError, AttributeError):
    pass

import google.auth
import mesop as me
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.wsgi import WSGIMiddleware
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    StreamingResponse,
)
from fastapi.staticfiles import StaticFiles
from google.auth import impersonated_credentials
from google.cloud import storage
from pydantic import BaseModel
from starlette.responses import Response

import pages.brand_adherence
import pages.character_sheet
import pages.imagen_upscale
import pages.shop_the_look
import pages.storyboarder
from app_factory import app
from common.identity import (
    ANONYMOUS_USER_EMAIL,
    INTERNAL_SESSION_ID_HEADER,
    INTERNAL_VERIFIED_EMAIL_HEADER,
    LOCAL_APP_ENVS,
    set_internal_scope_headers,
)
from common.svg_sanitizer import (
    MAX_SVG_INSPECT_BYTES,
    SvgSanitizationError,
    parse_and_sanitize_svg_layers,
)
from common.storage import _allowed_proxy_buckets, _is_proxy_bucket_allowed
from common.http_security import (
    CORRELATION_ID_HEADER,
    HSTS_HEADER,
    HSTS_VALUE,
    SVG_SANDBOX_CSP,
    build_media_proxy_headers,
    correlation_id_var,
    effective_host,
    public_error_body,
    resolve_allowed_hosts,
    resolve_correlation_id,
    should_send_hsts,
)
from common.prompt_template_service import PromptTemplate
from common.utils import create_display_url, https_url_to_gcs_uri
from common.verified_identity import (
    get_verified_user_identity,
    validate_serving_environment,
)
from config import default as config
from models.video_processing import GifSourceRejectedError, convert_mp4_to_gif
from pages import about as about_page
from pages import banana_studio as banana_studio_page
from pages import character_consistency as character_consistency_page
from pages import chirp_3hd as chirp_3hd_page
from pages import config as config_page
from pages import gemini_image_generation as gemini_image_generation_page
from pages import gemini_tts as gemini_tts_page
from pages import gemini_writers_workshop as gemini_writers_workshop_page
from pages import guideline_analysis as guideline_analysis_page
from pages import home as home_page
from pages import imagen as imagen_page
from pages import interior_design_v2 as interior_design_page
from pages import lyria as lyria_page
from pages import omni as omni_page
from pages import pixie_compositor as pixie_compositor_page
from pages import portraits as motion_portraits
from pages import selfie as selfie_page
from pages import starter_pack as starter_pack_page
from pages import test_proxy_caching as test_proxy_caching_page
from pages import veo
from pages import vto as vto_page
from pages import welcome as welcome_page
from pages.library_v2 import page as library_v2_page
from pages.test_async_veo import page as test_async_veo_page
from pages.test_character_consistency import page as test_character_consistency_page
from pages.test_index import page as test_index_page
from pages.test_infinite_scroll import test_infinite_scroll_page
from pages.test_media_chooser import page as test_media_chooser_page
from pages.test_pixie_compositor import test_pixie_compositor_page
from pages.test_svg import test_svg_page
from pages.test_uploader import test_uploader_page
from pages.test_vto_prompt_generator import page as test_vto_prompt_generator_page
from routers import veo_router
from state.state import AppState
from workflows.retro_games import page as retro_games

# Object Rotation ("Edit Images") is gated behind EDIT_IMAGES_ENABLED and is
# disabled by default (product decision; see config/default.py). Only import the
# page module — which self-registers its @me.page("/object-rotation") route — when
# the feature is enabled, so the page is neither shown in nav nor reachable by URL.
if config.Default.EDIT_IMAGES_ENABLED:
    from pages import object_rotation as object_rotation_page


class UserInfo(BaseModel):
    email: str | None
    agent: str | None


PUBLIC_PATH_PREFIXES = ("/healthz", "/readyz", "/favicon.ico")


def _is_public_path(path: str) -> bool:
    """Return True only for a public prefix or a sub-path of one.

    Matches on a path-segment boundary so a public prefix like ``/healthz`` does
    not match an unrelated path such as ``/healthzXYZ`` (audit LOW-2).
    """
    return any(
        path == prefix or path.startswith(prefix + "/")
        for prefix in PUBLIC_PATH_PREFIXES
    )


# Serve/boot guard: refuse to serve with a mock (local) identity on a managed
# platform (audit LOW-3). Runs when the server process boots (this module is the
# serving entrypoint), not during unit tests, which do not import main.
validate_serving_environment()


# FastAPI server with Mesop
router = APIRouter()
app.include_router(router)


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return FileResponse("assets/favicon.ico")


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
async def readyz():
    return {"status": "ok"}


# Define allowed origins for CORS


from starlette.concurrency import run_in_threadpool


class HostAllowlistMiddleware:
    """Pin the Host header the app (and Mesop's CSRF check) sees to an allowlist.

    Mesop rejects a cross-site ``/__ui__`` POST by comparing the ``Origin``
    hostname with the request ``Host``. Behind a load balancer the ``Host`` can
    be internal, so the public host arrives in ``X-Forwarded-Host``. That header
    is client-controllable, so it replaces ``Host`` only when its hostname is in
    ``ALLOWED_HOSTS``; requests for any other host get a 400. Health probes are
    exempt because platform probes do not send the public hostname.
    """

    def __init__(self, app, allowed_hosts: frozenset[str] | None) -> None:  # noqa: ANN001
        self.app = app
        self.allowed_hosts = allowed_hosts

    async def __call__(self, scope, receive, send) -> None:  # noqa: ANN001
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = scope["headers"]
        host = next((v.decode("latin-1") for k, v in headers if k == b"host"), None)
        forwarded = [
            v.decode("latin-1") for k, v in headers if k == b"x-forwarded-host"
        ]
        new_host = effective_host(host, forwarded, self.allowed_hosts)
        if new_host is None:
            if _is_public_path(scope.get("path", "")):
                await self.app(scope, receive, send)
                return
            if scope["type"] == "websocket":
                await send({"type": "websocket.close", "code": 1008})
                return
            response = PlainTextResponse("Invalid host header", status_code=400)
            await response(scope, receive, send)
            return
        if new_host != host:
            scope = dict(scope)
            scope["headers"] = [(k, v) for k, v in headers if k != b"host"] + [
                (b"host", new_host.encode("latin-1")),
            ]
        await self.app(scope, receive, send)


# HostAllowlistMiddleware is registered below (just inside set_correlation_id)
# so add_global_csp reads the validated Host for HSTS and invalid hosts fail
# fast before IAP JWT verification while still receiving X-Correlation-ID.

# No CORS by default: the Mesop UI and its web components only call this app
# same-origin. Credentialed cross-origin access is granted only to origins an
# operator lists explicitly (or matches with an opt-in regex).
_cors_origins = [o for o in config.Default.CORS_ALLOWED_ORIGINS if o != "*"]
if _cors_origins or config.Default.CORS_ORIGIN_REGEX:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_origin_regex=config.Default.CORS_ORIGIN_REGEX or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


@app.get("/api/convert_to_gif")
def convert_to_gif(gcs_uri: str, request: Request):
    """Converts an MP4 video in one of the app's buckets to a GIF in GCS.

    Same guards as ``/api/get_signed_url``: authentication outside local dev and
    the fail-closed bucket allowlist, so a caller cannot make the service
    account download objects from any bucket it can read. Size and duration
    limits are enforced in ``convert_mp4_to_gif``.
    """
    user_email = request.scope.get("MESOP_USER_EMAIL")
    if config.Default.APP_ENV not in LOCAL_APP_ENVS and (
        not user_email or user_email == ANONYMOUS_USER_EMAIL
    ):
        return JSONResponse({"error": "Forbidden"}, status_code=403)

    normalized_uri = https_url_to_gcs_uri(gcs_uri)
    bucket_name, _, blob_name = normalized_uri.removeprefix("gs://").partition("/")
    if not normalized_uri.startswith("gs://") or not blob_name:
        return JSONResponse({"error": "Invalid gcs_uri"}, status_code=400)
    if not _is_proxy_bucket_allowed(bucket_name):
        return JSONResponse({"error": "Object not found"}, status_code=404)

    try:
        uri = convert_mp4_to_gif(normalized_uri, user_email)

        return {"url": create_display_url(uri)}
    except GifSourceRejectedError as e:
        return JSONResponse({"error": str(e)}, status_code=e.status_code)
    except Exception as e:
        # Log the detail server-side; never echo internal error text to the client.
        print(f"Error generating GIF [{correlation_id_var.get()}]: {e}")
        return JSONResponse({"error": "Failed to generate GIF"}, status_code=500)


@app.get("/api/get_signed_url")
def get_signed_url(request: Request, gcs_uri: str):
    """Generates a signed URL for an object in one of the app's own buckets.

    Mirrors the ``/media`` proxy's guards: authentication outside local dev and a
    fail-closed bucket allowlist. Without them any caller could obtain a signed
    URL, minted by the runtime service account, for an object in ANY bucket that
    service account can read.
    """
    user_email = request.scope.get("MESOP_USER_EMAIL")
    if config.Default.APP_ENV not in LOCAL_APP_ENVS and (
        not user_email or user_email == ANONYMOUS_USER_EMAIL
    ):
        return JSONResponse({"error": "Forbidden"}, status_code=403)

    # Accept gs:// URIs (and GCS https/proxy URLs, normalized to gs://).
    normalized_uri = https_url_to_gcs_uri(gcs_uri)
    if not normalized_uri.startswith("gs://"):
        return JSONResponse({"error": "Invalid gcs_uri"}, status_code=400)
    bucket_name, _, blob_name = normalized_uri.removeprefix("gs://").partition("/")
    if not blob_name:
        return JSONResponse({"error": "Invalid gcs_uri"}, status_code=400)

    # Same generic 404 as a missing object so the endpoint is not an oracle for
    # which buckets exist or are readable.
    if not _is_proxy_bucket_allowed(bucket_name):
        return JSONResponse({"error": "Object not found"}, status_code=404)

    try:
        credentials, _ = google.auth.default()

        signing_credentials = impersonated_credentials.Credentials(
            source_credentials=credentials,
            target_principal=config.Default.SERVICE_ACCOUNT_EMAIL,
            target_scopes=["https://www.googleapis.com/auth/devstorage.read_only"],
        )

        storage_client = storage.Client()
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(blob_name)

        signed_url = blob.generate_signed_url(
            version="v4",
            expiration=datetime.timedelta(minutes=15),
            method="GET",
            credentials=signing_credentials,
        )

        return {"signed_url": signed_url}
    except Exception as e:
        error_message = str(e)
        print(
            f"Error generating signed url [{correlation_id_var.get()}]: {error_message}",
        )
        if "private key" in error_message:
            print(
                "This error often occurs in a local development environment. "
                "Please ensure you have authenticated with service account impersonation by running: "
                "gcloud auth application-default login --impersonate-service-account=<YOUR_SERVICE_ACCOUNT_EMAIL>",
            )
        # Do not echo internal error details to the client (log above only).
        return JSONResponse({"error": "Failed to generate signed URL"}, status_code=500)


@app.get("/api/svg-layers")
def get_svg_layers(request: Request, gcs_uri: str):
    """Sanitize a layered SVG in an allowed GCS bucket and return inspectable layers.

    Mirrors ``/media`` and ``/api/get_signed_url`` guards: requires verified
    authentication outside local dev, enforces the fail-closed bucket allowlist,
    restricts to ``.svg`` objects under ``MAX_SVG_INSPECT_BYTES``, and strips
    all active/external SVG content via ``parse_and_sanitize_svg_layers``.
    """
    user_email = request.scope.get("MESOP_USER_EMAIL")
    if config.Default.APP_ENV not in LOCAL_APP_ENVS and (
        not user_email or user_email == ANONYMOUS_USER_EMAIL
    ):
        return JSONResponse({"error": "Forbidden"}, status_code=403)

    normalized_uri = https_url_to_gcs_uri(gcs_uri)
    if not normalized_uri.startswith("gs://"):
        return JSONResponse({"error": "Invalid gcs_uri"}, status_code=400)
    bucket_name, _, blob_name = normalized_uri.removeprefix("gs://").partition("/")
    if not blob_name or not blob_name.split("?", 1)[0].lower().endswith(".svg"):
        return JSONResponse({"error": "Expected an .svg gcs_uri"}, status_code=400)

    if not _is_proxy_bucket_allowed(bucket_name):
        return JSONResponse({"error": "Object not found"}, status_code=404)

    try:
        storage_client = get_proxy_storage_client()
        blob = storage_client.bucket(bucket_name).blob(blob_name)
        if not blob.exists():
            return JSONResponse({"error": "Object not found"}, status_code=404)

        blob.reload()
        if blob.size is not None and blob.size > MAX_SVG_INSPECT_BYTES:
            return JSONResponse(
                {"error": "SVG exceeds maximum inspectable size"},
                status_code=413,
            )

        raw_bytes = blob.download_as_bytes()
        sanitized = parse_and_sanitize_svg_layers(raw_bytes)
        return JSONResponse(
            sanitized.to_dict(),
            headers={
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, max-age=300",
            },
        )
    except SvgSanitizationError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except Exception as exc:
        print(
            f"Error inspecting SVG layers [{correlation_id_var.get()}]: {exc}",
        )
        return JSONResponse(
            {"error": "Failed to inspect SVG layers"},
            status_code=500,
        )


@app.middleware("http")
async def add_global_csp(request: Request, call_next):
    response = await call_next(request)
    # Preserve the explicit /media SVG/XML/HTML sandbox CSP while still
    # replacing Mesop's restrictive default nonce-only CSP on UI pages so
    # Lit web components loaded from cdn.jsdelivr.net / esm.sh continue to work.
    if response.headers.get("content-security-policy") != SVG_SANDBOX_CSP:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://esm.sh https://cdn.jsdelivr.net; "
            "connect-src 'self' https://esm.sh https://cdn.jsdelivr.net https://storage.cloud.google.com https://storage.googleapis.com https://*.googleusercontent.com; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com http://fonts.googleapis.com/; "
            "font-src 'self' data: https://fonts.gstatic.com https://fonts.googleapis.com http://fonts.googleapis.com;"
            "img-src 'self' data: blob: https://google-ai-skin-tone-research.imgix.net https://storage.cloud.google.com https://storage.googleapis.com https://*.googleusercontent.com; "
            "media-src 'self' https://deepmind.google https://storage.cloud.google.com https://storage.googleapis.com https://*.googleusercontent.com; "
            "worker-src 'self' blob:;"
        )
    # HSTS only in deployed environments over a real host: a browser that sees it
    # on localhost would refuse plain-HTTP local testing for a year.
    if should_send_hsts(config.Default.APP_ENV, request.url.hostname):
        response.headers[HSTS_HEADER] = HSTS_VALUE
    return response


@app.middleware("http")
async def set_request_context(request: Request, call_next):
    # Identity comes ONLY from the cryptographically verified source. In a
    # deployed env this verifies the IAP assertion; plaintext identity headers
    # are never trusted. Verification is CPU-bound (with an occasional cached cert
    # fetch), so run it off the event loop.
    identity = await run_in_threadpool(get_verified_user_identity, request.headers)
    user_email = identity.email if identity else ANONYMOUS_USER_EMAIL

    if (
        config.Default.REQUIRE_AUTHENTICATED_USER
        and identity is None
        and not _is_public_path(request.url.path)
    ):
        # App-level denial: IAP already intercepts truly unauthenticated users, so
        # a request reaching here without a verified identity is forbidden (403).
        return JSONResponse({"detail": "Forbidden"}, status_code=403)

    # Generate the session id ONCE and use the same value everywhere below (scope
    # key, internal bridge header, and the response cookie) so AppState, the ASGI
    # consumers, and the client cookie never disagree.
    session_id = request.cookies.get("session_id")
    if not session_id:
        session_id = str(uuid.uuid4())

    # ASGI scope keys — consumed directly by the ASGI-layer handlers
    # (veo_router, get_media_proxy, convert_to_gif). Left as-is (Phase 4).
    request.scope["MESOP_USER_EMAIL"] = user_email
    request.scope["MESOP_SESSION_ID"] = session_id

    # ASGI->WSGI bridge (Vuln #4 HIGH-2 transport fix + LOW-4 session transport).
    # WSGIMiddleware.build_environ copies ONLY headers into the WSGI environ, not
    # custom scope keys, so the Mesop AppState (WSGI) cannot see the scope values
    # above. Carry the ALREADY-verified email and the server-owned session id
    # across as dedicated internal headers. set_internal_scope_headers strips any
    # client-supplied copy BEFORE setting exactly one server value, so a client
    # can neither inject nor append to them. These headers are never an identity
    # input to the verifier.
    set_internal_scope_headers(
        request.scope,
        {
            INTERNAL_VERIFIED_EMAIL_HEADER: user_email,
            INTERNAL_SESSION_ID_HEADER: session_id,
        },
    )

    # Pass GA ID to Mesop context if it exists
    if config.Default.GA_MEASUREMENT_ID:
        request.scope["MESOP_GA_MEASUREMENT_ID"] = config.Default.GA_MEASUREMENT_ID

    response = await call_next(request)
    response.set_cookie(
        key="session_id",
        value=session_id,
        httponly=True,
        samesite="Lax",
    )
    return response


# Registered after add_global_csp and set_request_context (LIFO) so downstream
# middleware sees the validated, proxy-forwarded Host (preserving HSTS behind
# loopback-rewriting proxies) and rejected requests fail before auth checks,
# while staying inside set_correlation_id so 400 responses stay tagged.
app.add_middleware(
    HostAllowlistMiddleware,
    allowed_hosts=resolve_allowed_hosts(
        config.Default.ALLOWED_HOSTS,
        config.Default.API_BASE_URL,
        config.Default.APP_ENV,
    ),
)


@app.middleware("http")
async def set_correlation_id(request: Request, call_next) -> Response:  # noqa: ANN001
    """Tag every request with a correlation id (gmcs-0lo.6).

    Defined after ``set_request_context`` so it is the outermost of the
    decorator middlewares and therefore also tags that middleware's early
    rejections. A well-formed incoming ``X-Correlation-ID`` is honored (so a
    caller or upstream proxy can trace a request end to end); otherwise a new
    UUID4 is generated. This is intentionally NOT the Mesop session id: it
    identifies one HTTP request, not a user's sequence of actions.
    """
    correlation_id = resolve_correlation_id(request.headers.get(CORRELATION_ID_HEADER))
    request.state.correlation_id = correlation_id
    token = correlation_id_var.set(correlation_id)
    try:
        response = await call_next(request)
    finally:
        correlation_id_var.reset(token)
    response.headers[CORRELATION_ID_HEADER] = correlation_id
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Return a generic 500 in deployed envs; full detail only in local dev."""
    correlation_id = getattr(request.state, "correlation_id", "-")
    print(
        f"Unhandled error [{correlation_id}] {request.method} {request.url.path}: "
        f"{type(exc).__name__}: {exc}",
    )
    return JSONResponse(
        public_error_body(exc, config.Default.APP_ENV, correlation_id),
        status_code=500,
        headers={CORRELATION_ID_HEADER: correlation_id},
    )


# Test page routes are left as is, they don't need the scaffold
me.page(path="/test_character_consistency", title="Test Character Consistency")(
    test_character_consistency_page,
)
me.page(path="/test_index", title="Test Index")(test_index_page)
me.page(path="/test_infinite_scroll", title="Test Infinite Scroll")(
    test_infinite_scroll_page,
)
me.page(path="/test_pixie_compositor", title="Test Pixie Compositor")(
    test_pixie_compositor_page,
)
me.page(path="/test_uploader", title="Test Uploader")(test_uploader_page)
me.page(path="/test_vto_prompt_generator", title="Test VTO Prompt Generator")(
    test_vto_prompt_generator_page,
)
me.page(path="/test_svg", title="Test SVG")(test_svg_page)
me.page(path="/test_media_chooser", title="Test Media Chooser")(test_media_chooser_page)
me.page(path="/test_async_veo", title="Test Async Veo")(test_async_veo_page)

# Global storage client instance to reuse connections
_proxy_storage_client = None


def get_proxy_storage_client():
    global _proxy_storage_client
    if _proxy_storage_client is None:
        _proxy_storage_client = storage.Client()
    return _proxy_storage_client


# Add a new endpoint to proxy GCS media for better caching.
@app.get("/media/{bucket_name}/{object_path:path}")
def get_media_proxy(request: Request, bucket_name: str, object_path: str):
    """Securely proxies a GCS object, checking for IAP authentication."""
    # Consume the verified identity the middleware placed on the request; no
    # bespoke identity derivation here (Vuln #4, Phase 4).
    user_email = request.scope.get("MESOP_USER_EMAIL")

    # Enforce authentication in any environment that is not a canonical local dev
    # environment (aligned with common.identity.LOCAL_APP_ENVS).
    if config.Default.APP_ENV not in LOCAL_APP_ENVS and (
        not user_email or user_email == ANONYMOUS_USER_EMAIL
    ):
        raise HTTPException(status_code=403, detail="Forbidden")

    # Bucket allowlist enforcement (READ-SWEEP-B, defense-in-depth): the bucket
    # name arrives from the request path, so without this check an authenticated
    # caller could proxy objects from ANY bucket the app's service account can
    # read, not just the app's own media buckets. Restrict to the configured
    # allowlist and fail closed. Reject with the SAME generic 404 used for a
    # missing object so this does not become an oracle that distinguishes
    # "bucket not allowed" from "object does not exist".
    if not _is_proxy_bucket_allowed(bucket_name):
        raise HTTPException(status_code=404, detail="Object not found")

    try:
        storage_client = get_proxy_storage_client()
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(object_path)

        if not blob.exists():
            raise HTTPException(status_code=404, detail="Object not found")

        blob.reload()
        content_type = blob.content_type

        effective_media_type, headers = build_media_proxy_headers(
            content_type,
            object_path,
        )

        # Stream the file content directly from GCS to the user.
        stream = blob.open("rb")
        return StreamingResponse(
            stream,
            media_type=effective_media_type,
            headers=headers,
        )

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error proxying GCS object [{correlation_id_var.get()}]: {e}")
        raise HTTPException(status_code=500, detail="Internal server error")


@app.get("/")
def home() -> RedirectResponse:
    return RedirectResponse(url="/home")


# Use this to mount the static files for the Mesop app
app.mount(
    "/static",
    StaticFiles(
        directory=os.path.join(
            os.path.dirname(inspect.getfile(me)),
            "web",
            "src",
            "app",
            "prod",
            "web_package",
        ),
    ),
    name="static",
)

app.include_router(veo_router.router)


app.mount(
    "/",
    WSGIMiddleware(
        me.create_wsgi_app(debug_mode=os.environ.get("DEBUG_MODE", "") == "true"),
    ),
)


if __name__ == "__main__":
    import uvicorn

    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8080"))

    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=True,
        reload_includes=["*.py", "*.js"],
        timeout_graceful_shutdown=0,
        proxy_headers=True,
    )
