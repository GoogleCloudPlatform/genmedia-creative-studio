# Copyright 2025 Google LLC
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

"""Prove-It tests for the media-proxy bucket allowlist (READ-SWEEP-B).

The ``/media/{bucket_name}/{object_path:path}`` route takes the bucket name
straight from the request path. Without an allowlist, an authenticated caller
can make the app's service account stream objects out of ANY bucket it can read
-- not just the app's own media buckets.

These tests assert the fixed behaviour:

* a request for the app's own configured bucket is still served, and
* a request for a bucket OUTSIDE the configured allowlist is rejected with a
  generic 404 BEFORE any GCS access happens (fail-closed), and
* an empty/unconfigured allowlist rejects everything (does not degrade to
  "allow all").

Pre-fix, the out-of-allowlist case returns 200 and streams the foreign bucket;
that is the regression these tests lock down.
"""

import io
import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

# Ensure dummy env vars exist for model client initialization during module
# import (mirrors test/conftest.py so the module is importable without GCP).
os.environ.setdefault("PROJECT_ID", "test-project")
os.environ.setdefault("LOCATION", "us-central1")
os.environ.setdefault("VEO_PROJECT_ID", "test-project")
os.environ.setdefault("VEO_LOCATION", "us-central1")

# Mock parselmouth if not installed in the testing environment.
for _mod in ("parselmouth", "parselmouth.praat"):
    if _mod not in sys.modules:
        try:  # pragma: no cover - import side effect
            __import__(_mod)
        except ImportError:
            sys.modules[_mod] = MagicMock()

from fastapi.testclient import TestClient  # noqa: E402

from common.http_security import safe_attachment_filename  # noqa: E402
from common.svg_sanitizer import (  # noqa: E402
    SvgSanitizationError,
    parse_and_sanitize_svg_layers,
)
import components.gemini_image.gallery as gallery_mod  # noqa: E402
import main  # noqa: E402

LEGIT_BUCKET = "legit-app-bucket"
FOREIGN_BUCKET = "some-other-victim-bucket"
OBJECT_PATH = "images/example.png"


def _fake_storage_client_factory():
    """Return a storage-client factory whose blobs always 'exist'.

    Also exposes the created mock client so tests can assert whether the GCS
    client was touched at all (it must NOT be for a rejected bucket).
    """
    blob = MagicMock()
    blob.exists.return_value = True
    blob.content_type = "image/png"
    blob.open.return_value = io.BytesIO(b"fake-object-bytes")

    bucket = MagicMock()
    bucket.blob.return_value = blob

    client = MagicMock()
    client.bucket.return_value = bucket

    def factory():
        return client

    factory.client = client
    return factory


@pytest.fixture
def storage_factory(monkeypatch):
    factory = _fake_storage_client_factory()
    monkeypatch.setattr(main, "get_proxy_storage_client", factory)
    return factory


@pytest.fixture
def configured_allowlist(monkeypatch):
    """Pin the app config so the allowlist is exactly {LEGIT_BUCKET}."""
    monkeypatch.setattr(main.config.Default, "GENMEDIA_BUCKET", LEGIT_BUCKET)
    monkeypatch.setattr(main.config.Default, "VIDEO_BUCKET", "")
    monkeypatch.setattr(main.config.Default, "IMAGE_BUCKET", "")
    monkeypatch.setattr(main.config.Default, "GCS_ASSETS_BUCKET", "")
    if hasattr(main.config.Default, "MEDIA_BUCKET"):
        monkeypatch.setattr(main.config.Default, "MEDIA_BUCKET", "")


@pytest.fixture
def client():
    return TestClient(main.app)


def test_legitimate_bucket_is_still_served(
    client, storage_factory, configured_allowlist
):
    """A request for the app's own configured bucket is proxied normally."""
    resp = client.get(f"/media/{LEGIT_BUCKET}/{OBJECT_PATH}")

    assert resp.status_code == 200
    assert resp.content == b"fake-object-bytes"
    # The legit bucket actually reached GCS.
    storage_factory.client.bucket.assert_called_once_with(LEGIT_BUCKET)


def test_out_of_allowlist_bucket_is_rejected(
    client, storage_factory, configured_allowlist
):
    """A bucket outside the allowlist is rejected with a generic 404.

    Pre-fix this returned 200 and streamed the foreign bucket. The GCS client
    must not be touched at all (fail-closed before any storage access).
    """
    resp = client.get(f"/media/{FOREIGN_BUCKET}/secrets/private.key")

    assert resp.status_code == 404
    # Generic not-found, identical to a missing object -> no oracle.
    assert resp.json() == {"detail": "Object not found"}
    # Critically: we never reached out to GCS for the foreign bucket.
    storage_factory.client.bucket.assert_not_called()


def test_empty_allowlist_fails_closed(client, storage_factory, monkeypatch):
    """An unconfigured allowlist must reject everything, not allow all."""
    monkeypatch.setattr(main.config.Default, "GENMEDIA_BUCKET", "")
    monkeypatch.setattr(main.config.Default, "VIDEO_BUCKET", "")
    monkeypatch.setattr(main.config.Default, "IMAGE_BUCKET", "")
    monkeypatch.setattr(main.config.Default, "GCS_ASSETS_BUCKET", "")
    if hasattr(main.config.Default, "MEDIA_BUCKET"):
        monkeypatch.setattr(main.config.Default, "MEDIA_BUCKET", "")

    assert main._allowed_proxy_buckets() == set()

    resp = client.get(f"/media/{LEGIT_BUCKET}/{OBJECT_PATH}")

    assert resp.status_code == 404
    storage_factory.client.bucket.assert_not_called()


def test_allowlist_ignores_config_path_prefix(monkeypatch):
    """Config values may embed a path prefix / gs:// scheme; only the bucket
    component is used for the allowlist comparison."""
    monkeypatch.setattr(main.config.Default, "GENMEDIA_BUCKET", "app-bucket")
    monkeypatch.setattr(main.config.Default, "VIDEO_BUCKET", "app-bucket/videos")
    monkeypatch.setattr(main.config.Default, "IMAGE_BUCKET", "gs://image-bucket/images")
    monkeypatch.setattr(main.config.Default, "GCS_ASSETS_BUCKET", "")
    if hasattr(main.config.Default, "MEDIA_BUCKET"):
        monkeypatch.setattr(main.config.Default, "MEDIA_BUCKET", "")

    allowed = main._allowed_proxy_buckets()

    assert allowed == {"app-bucket", "image-bucket"}
    assert main._is_proxy_bucket_allowed("app-bucket") is True
    assert main._is_proxy_bucket_allowed("image-bucket") is True
    assert main._is_proxy_bucket_allowed("videos") is False
    assert main._is_proxy_bucket_allowed("") is False


@pytest.mark.parametrize(
    ("object_path", "blob_mime"),
    [
        ("gemini_image_generations/poster.svg", "image/svg+xml"),
        ("gemini_image_generations/poster.svg", "application/octet-stream"),
        ("gemini_image_generations/unlabeled", "image/svg+xml; charset=utf-8"),
        ("gemini_image_generations/payload.xml", "text/xml"),
        ("gemini_image_generations/payload.html", "text/html"),
    ],
)
def test_media_proxy_hardens_svg_and_active_documents(
    client,
    storage_factory,
    configured_allowlist,
    object_path,
    blob_mime,
):
    """SVG/XML/HTML served through /media must get sandbox CSP, nosniff, and attachment disposition."""
    blob = storage_factory.client.bucket.return_value.blob.return_value
    blob.content_type = blob_mime
    blob.open.return_value = io.BytesIO(
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    )

    resp = client.get(f"/media/{LEGIT_BUCKET}/{object_path}")

    assert resp.status_code == 200
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    # Critically: add_global_csp must NOT overwrite this with 'unsafe-inline'.
    assert resp.headers["Content-Security-Policy"] == "default-src 'none'; sandbox"
    assert resp.headers["Content-Disposition"].startswith('attachment; filename="')
    if object_path.endswith(".svg"):
        assert resp.headers["content-type"].startswith("image/svg+xml")


def test_media_proxy_png_keeps_inline_rendering_and_nosniff(
    client,
    storage_factory,
    configured_allowlist,
):
    """Standard raster PNGs get nosniff but stay inline (no attachment header)."""
    resp = client.get(f"/media/{LEGIT_BUCKET}/{OBJECT_PATH}")

    assert resp.status_code == 200
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert "Content-Disposition" not in resp.headers
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]


def test_safe_attachment_filename_sanitizes_header_injection():
    """Malicious characters in object paths are stripped from Content-Disposition."""
    assert safe_attachment_filename('dir/bad"name\r\nX-Evil:1.svg') == "bad_name_X-Evil_1.svg"
    assert safe_attachment_filename("///...") == "download.svg"


def test_global_csp_still_overrides_mesop_default_csp_for_web_components(
    monkeypatch,
):
    """Regression: add_global_csp must still replace Mesop's default nonce-only CSP on UI pages.

    Only the explicit /media SVG sandbox CSP (default-src 'none'; sandbox) is
    preserved; Mesop page responses must receive the Studio CSP allowing
    https://cdn.jsdelivr.net and https://esm.sh for Lit web components.
    """
    monkeypatch.setattr(main.config.Default, "APP_ENV", "local")
    client = TestClient(main.app)

    resp = client.get("/home")
    assert resp.status_code == 200
    csp = resp.headers.get("content-security-policy", "")
    assert "https://cdn.jsdelivr.net" in csp
    assert "https://esm.sh" in csp
    assert "sandbox" not in csp


def test_svg_sanitizer_extracts_nb3_layers_defs_and_strips_xss():
    """Verify allowlist SVG sanitizer handles real NB3 layered SVGs and strips active payloads."""
    sample_svg = b"""<?xml version="1.0" encoding="UTF-8"?>
    <svg xmlns="http://www.w3.org/2000/svg"
         xmlns:xlink="http://www.w3.org/1999/xlink"
         viewBox="0 0 1408 792" width="1408" height="792"
         onload="alert(1)">
      <script>alert('xss')</script>
      <foreignObject width="100" height="100"><body xmlns="http://www.w3.org/1999/xhtml"><script>bad()</script></body></foreignObject>
      <defs>
        <filter id="drop-shadow"><feGaussianBlur stdDeviation="4" /></filter>
        <g id="subject-foreground">
          <image xlink:href="data:image/png;base64,iVBORw0KGgo=" width="1408" height="792" onclick="evil()" />
        </g>
        <g id="unused-def"><rect width="10" height="10" /></g>
      </defs>
      <g id="layer-background">
        <image href="data:image/jpeg;base64,/9j/4AAQ=" width="1408" height="792" />
        <image href="https://evil.example/tracker.png" width="10" height="10" />
      </g>
      <g id="layer-foreground" style="opacity: 0.9; background: url(https://evil.example/bg.png)">
        <use href="#subject-foreground" filter="url(#drop-shadow)" />
        <a href="javascript:alert(2)"><rect width="50" height="50" /></a>
      </g>
      <g id="layer-title">
        <text x="40" y="80" font-size="48">Hello</text>
        <path d="M0 0 L10 10" stroke="#000" />
      </g>
    </svg>"""

    doc = parse_and_sanitize_svg_layers(sample_svg)
    assert doc.view_box == "0 0 1408 792"
    assert doc.width == 1408.0
    assert doc.height == 792.0
    assert len(doc.layers) == 3

    bg, fg, title = doc.layers
    assert bg.id == "layer-background"
    assert bg.label == "Background"
    assert bg.badges == ["JPEG"]
    assert bg.referenced_def_ids == []
    assert bg.raster_mime == "image/jpeg"
    assert bg.raster_ext == "jpg"
    assert bg.raster_source == "inline"
    assert "evil.example" not in bg.markup
    assert "data:image/jpeg;base64,/9j/4AAQ=" in bg.markup

    assert fg.id == "layer-foreground"
    assert fg.label == "Foreground"
    assert "Cutout PNG" in fg.badges
    assert "Filter" in fg.badges
    assert set(fg.referenced_def_ids) == {"subject-foreground", "drop-shadow"}
    assert "unused-def" not in fg.referenced_def_ids
    assert fg.raster_mime == "image/png"
    assert fg.raster_ext == "png"
    assert fg.raster_source == "def:subject-foreground"
    # Active & external payloads strictly removed
    combined = fg.markup + "".join(doc.defs_by_id.values())
    assert "<script" not in combined.lower()
    assert "foreignobject" not in combined.lower()
    assert "javascript:" not in combined.lower()
    assert "onclick" not in combined.lower()
    assert "onload" not in combined.lower()
    assert "evil.example" not in combined.lower()
    assert "opacity: 0.9" in fg.markup

    assert title.id == "layer-title"
    assert "Text" in title.badges
    assert "Vector" in title.badges

    # XXE / DOCTYPE rejected before XML parsing
    xxe = b'<!DOCTYPE svg [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><svg>&xxe;</svg>'
    with pytest.raises(SvgSanitizationError, match="DOCTYPE"):
        parse_and_sanitize_svg_layers(xxe)

    # Non-SVG root rejected
    with pytest.raises(SvgSanitizationError, match="not <svg>"):
        parse_and_sanitize_svg_layers(b"<html><body>hi</body></html>")


def test_api_svg_layers_enforces_authz_allowlist_and_returns_sanitized_json(
    client,
    storage_factory,
    configured_allowlist,
    monkeypatch,
):
    """GET /api/svg-layers enforces auth, bucket allowlist, .svg extension, size cap, and sanitizes."""
    blob = storage_factory.client.bucket.return_value.blob.return_value
    blob.size = 512
    blob.download_as_bytes.return_value = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        b'<script>alert(1)</script>'
        b'<g id="layer-main"><rect width="100" height="100" fill="#fff"/></g>'
        b"</svg>"
    )

    # 1. Valid allowed bucket .svg returns sanitized layers + nosniff
    resp = client.get(
        "/api/svg-layers",
        params={"gcs_uri": f"gs://{LEGIT_BUCKET}/gemini_image_generations/art.svg"},
    )
    assert resp.status_code == 200
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    body = resp.json()
    assert body["viewBox"] == "0 0 100 100"
    assert body["layerCount"] == 1
    assert body["layers"][0]["id"] == "layer-main"
    assert "<script" not in body["layers"][0]["markup"].lower()

    # 2. Non-.svg extension rejected with 400
    bad_ext = client.get(
        "/api/svg-layers",
        params={"gcs_uri": f"gs://{LEGIT_BUCKET}/gemini_image_generations/photo.png"},
    )
    assert bad_ext.status_code == 400

    # 3. Disallowed bucket rejected with generic 404 (fail closed, no oracle)
    bad_bucket = client.get(
        "/api/svg-layers",
        params={"gcs_uri": "gs://some-other-bucket/secret.svg"},
    )
    assert bad_bucket.status_code == 404
    assert bad_bucket.json() == {"error": "Object not found"}

    # 4. Oversized SVG (> 25 MiB) rejected with 413 before download
    blob.size = 30 * 1024 * 1024
    too_big = client.get(
        "/api/svg-layers",
        params={"gcs_uri": f"gs://{LEGIT_BUCKET}/gemini_image_generations/huge.svg"},
    )
    assert too_big.status_code == 413
    blob.size = 512

    # 5. XXE payload rejected with 400
    blob.download_as_bytes.return_value = b'<!DOCTYPE foo><svg xmlns="http://www.w3.org/2000/svg"/>'
    xxe_resp = client.get(
        "/api/svg-layers",
        params={"gcs_uri": f"gs://{LEGIT_BUCKET}/gemini_image_generations/xxe.svg"},
    )
    assert xxe_resp.status_code == 400

    # 6. Unauthenticated caller in deployed APP_ENV rejected with 403
    monkeypatch.setattr(main.config.Default, "APP_ENV", "production")
    monkeypatch.setattr(main, "get_verified_user_identity", lambda _h: None)
    unauth = client.get(
        "/api/svg-layers",
        params={"gcs_uri": f"gs://{LEGIT_BUCKET}/gemini_image_generations/art.svg"},
    )
    assert unauth.status_code == 403


def test_gallery_svg_layer_viewer_toggle_tracks_active_uri(monkeypatch):
    """Gallery Inspect Layers toggle scopes to the current svg_uri and resets on new SVG."""
    toggle_state = gallery_mod._SvgLayerViewState()
    monkeypatch.setattr(gallery_mod.me, "state", lambda _cls: toggle_state)

    uri1 = "gs://bucket/gemini_image_generations/a.svg"
    uri2 = "gs://bucket/gemini_image_generations/b.svg"

    assert gallery_mod._is_inspecting_svg(uri1) is False
    gallery_mod._on_svg_view_mode_change(SimpleNamespace(key=uri1, value="layers"))
    assert gallery_mod._is_inspecting_svg(uri1) is True
    # New SVG automatically defaults back to Preview until user opts in
    assert gallery_mod._is_inspecting_svg(uri2) is False
    gallery_mod._on_svg_view_mode_change(SimpleNamespace(key=uri1, value="preview"))
    assert gallery_mod._is_inspecting_svg(uri1) is False


def test_svg_layer_viewer_uses_mesop_sys_theme_tokens():
    """Verify <svg-layer-viewer> uses Mesop's real --sys-* CSS tokens for dark mode."""
    js_path = (
        Path(__file__).resolve().parents[1]
        / "components"
        / "svg_layer_viewer"
        / "svg_layer_viewer.js"
    )
    source = js_path.read_text(encoding="utf-8")
    assert "--mesop-" not in source
    assert "--sys-on-surface" in source
    assert "--sys-surface-container-low" in source
    assert "--sys-outline-variant" in source
    assert "--sys-primary" in source


