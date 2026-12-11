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

"""Unit tests for Gemini Image Generation model registry and configuration."""

import base64
import io
import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn
from unittest.mock import MagicMock

import pytest
from PIL import Image

os.environ.setdefault("PROJECT_ID", "test-project")
os.environ.setdefault("LOCATION", "us-central1")
os.environ.setdefault("VEO_PROJECT_ID", "test-project")
os.environ.setdefault("VEO_LOCATION", "us-central1")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from common.error_handling import GenerationError
from config.gemini_image_models import (
    DEFAULT_GEMINI_IMAGE_MODEL_NAME,
    DEFAULT_GEMINI_IMAGE_VERSION_ID,
    GEMINI_IMAGE_MODELS,
    INTERACTIONS_API_REVISION,
    get_gemini_image_model_config,
    parse_custom_dimensions,
)
from models import gemini as gemini_mod


def test_gemini_31_flash_lite_config_lookup() -> None:
    """Test lookup of gemini-3.1-flash-lite-image by short ID and full model name."""
    by_short = get_gemini_image_model_config("3.1-flash-lite")
    assert by_short is not None
    assert by_short.model_name == "gemini-3.1-flash-lite-image"
    assert by_short.display_name == "Gemini 3.1 Flash-Lite"

    by_full = get_gemini_image_model_config("gemini-3.1-flash-lite-image")
    assert by_full is not None
    assert by_full == by_short


def test_gemini_31_flash_lite_capabilities() -> None:
    """Test capability restrictions for Nano Banana 2 Lite."""
    cfg = get_gemini_image_model_config("3.1-flash-lite")
    assert cfg is not None
    assert cfg.supported_image_sizes == [
        "1K",
    ], "NB2Lite must only support 1K image size."
    assert cfg.requires_base_url is True
    assert cfg.supports_search is False, "Grounding is not supported by NB2Lite."
    assert cfg.supports_thinking is True
    assert len(cfg.supported_aspect_ratios) == 14
    assert "video/mp4" in cfg.supported_input_mime_types


def test_gemini_25_flash_image_removed() -> None:
    """Regression: gemini-2.5-flash-image must not be a selectable option.

    The 2.5-flash entry was removed as deprecation hygiene while the surviving
    models (nano-banana-2.1 default and the 3.1 series) remain selectable.
    """
    model_names = {m.model_name for m in GEMINI_IMAGE_MODELS}
    version_ids = {m.version_id for m in GEMINI_IMAGE_MODELS}

    # Removed model is gone by both full name and short version ID.
    assert "gemini-2.5-flash-image" not in model_names
    assert "2.5-flash" not in version_ids
    assert get_gemini_image_model_config("gemini-2.5-flash-image") is None
    assert get_gemini_image_model_config("2.5-flash") is None

    # Surviving models remain present.
    assert "gemini-nano-banana-3" in model_names
    assert "gemini-nano-banana-2.1" in model_names
    assert "gemini-3.1-flash-image" in model_names
    assert "gemini-3.1-flash-lite-image" in model_names


def test_gemini_nano_banana_3_config_lookup_and_capabilities() -> None:
    """Pin doc- and live-verified capabilities for Nano Banana 3 (GA default)."""
    assert DEFAULT_GEMINI_IMAGE_MODEL_NAME == "gemini-nano-banana-3"
    assert DEFAULT_GEMINI_IMAGE_VERSION_ID == "nano-banana-3"

    by_short = get_gemini_image_model_config("nano-banana-3")
    by_full = get_gemini_image_model_config("gemini-nano-banana-3")
    assert by_short is not None
    assert by_full == by_short
    assert by_short.model_name == "gemini-nano-banana-3"
    assert by_short.display_name == "Gemini Nano Banana 3"
    assert by_short.button_label == "3"
    assert by_short.max_input_images == 14
    assert by_short.requires_base_url is False
    # 14 preset aspect ratios; 9:21 is NOT supported by NB3.
    assert len(by_short.supported_aspect_ratios) == 14
    assert "9:21" not in by_short.supported_aspect_ratios
    assert by_short.supported_image_sizes == ["1K", "2K", "4K", "8K"]
    assert by_short.supports_custom_dimensions is True
    assert by_short.supports_search is True
    assert by_short.supports_thinking is True
    assert by_short.supported_thinking_levels == ["MINIMAL", "MEDIUM", "HIGH"]
    assert by_short.supports_interactions is True
    assert by_short.supported_backgrounds == ["auto", "opaque", "transparent"]
    assert by_short.supported_upscale_sizes == ["2K", "4K", "8K"]
    assert by_short.supported_tasks == ["upscale", "svg_layering"]
    assert INTERACTIONS_API_REVISION == "2026-05-20"
    assert "image/heic" in by_short.supported_input_mime_types
    assert "application/pdf" in by_short.supported_input_mime_types
    assert "video/mp4" in by_short.supported_input_mime_types


def test_parse_custom_dimensions() -> None:
    """Validate NB3 custom WIDTHxHEIGHT parsing bounds (512..2048)."""
    assert parse_custom_dimensions("1536x768") == (1536, 768)
    assert parse_custom_dimensions("512x512") == (512, 512)
    assert parse_custom_dimensions("2048X2048") == (2048, 2048)
    assert parse_custom_dimensions("256x512") is None
    assert parse_custom_dimensions("4096x2048") is None
    assert parse_custom_dimensions("4K") is None
    assert parse_custom_dimensions("") is None
    assert parse_custom_dimensions(None) is None


def test_gemini_nano_banana_21_config_lookup() -> None:
    """Test lookup of gemini-nano-banana-2.1 by short ID and full model name."""
    by_short = get_gemini_image_model_config("nano-banana-2.1")
    assert by_short is not None
    assert by_short.model_name == "gemini-nano-banana-2.1"
    assert by_short.display_name == "Gemini Nano Banana 2.1"

    by_full = get_gemini_image_model_config("gemini-nano-banana-2.1")
    assert by_full is not None
    assert by_full == by_short


def test_gemini_nano_banana_21_capabilities() -> None:
    """Pin the doc-accurate capabilities for Nano Banana 2.1."""
    cfg = get_gemini_image_model_config("gemini-nano-banana-2.1")
    assert cfg is not None
    assert cfg.max_input_images == 14
    # Validated on the default Vertex endpoint (spike 2026-10-06): no base_url.
    assert cfg.requires_base_url is False
    assert cfg.supports_search is True, "NB2.1 supports Google/image search grounding."
    assert cfg.supports_thinking is True
    # Doc: 15 aspect ratios, including the portrait 9:21 ratio.
    assert len(cfg.supported_aspect_ratios) == 15
    assert "9:21" in cfg.supported_aspect_ratios
    # Doc resolutions: 1K/2K/4K.
    assert cfg.supported_image_sizes == ["1K", "2K", "4K"]
    # Doc input MIME adds HEIC/HEIF; video input is supported.
    assert "image/heic" in cfg.supported_input_mime_types
    assert "image/heif" in cfg.supported_input_mime_types
    assert "video/mp4" in cfg.supported_input_mime_types


def test_generate_and_save_persists_exception_media_item(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify _generate_and_save persists a reviewable MediaItem on exception (#1729)."""
    import pages.gemini_image_generation as page_mod

    fake_state = page_mod.PageState(
        selected_model="gemini-nano-banana-2.1",
        aspect_ratio="16:9",
        num_images_to_generate=1,
        previous_media_item_id="prev-123",
    )
    fake_app_state = MagicMock()
    fake_app_state.user_email = "tester@example.com"

    def fake_me_state(cls: type) -> object:
        if cls is page_mod.PageState:
            return fake_state
        return fake_app_state

    persisted_items: list[page_mod.MediaItem] = []

    def fake_add_to_firestore(item: page_mod.MediaItem) -> None:
        item.id = "failed-item-456"
        persisted_items.append(item)

    def fake_generate(**_kwargs: object) -> NoReturn:
        msg = "Vertex quota exceeded"
        raise RuntimeError(msg)

    def fake_snackbar(state: page_mod.PageState, message: str) -> object:
        state.snackbar_message = message
        state.show_snackbar = True
        yield

    monkeypatch.setattr(page_mod.me, "state", fake_me_state)
    monkeypatch.setattr(page_mod, "add_media_item_to_firestore", fake_add_to_firestore)
    monkeypatch.setattr(
        page_mod,
        "generate_image_from_prompt_and_images",
        fake_generate,
    )
    monkeypatch.setattr(page_mod, "show_snackbar", fake_snackbar)

    gen = page_mod._generate_and_save(
        base_prompt="A futuristic city",
        input_gcs_uris=["gs://bucket/ref.png"],
    )
    list(gen)

    assert len(persisted_items) == 1
    item = persisted_items[0]
    assert item.prompt == "A futuristic city"
    assert item.model == "gemini-nano-banana-2.1"
    assert item.aspect == "16:9"
    assert item.user_email == "tester@example.com"
    assert item.source_images_gcs == ["gs://bucket/ref.png"]
    assert item.related_media_item_id == "prev-123"
    assert item.error_message == "Vertex quota exceeded"
    assert item.generation_time is not None
    assert item.generation_time >= 0
    assert fake_state.previous_media_item_id == "failed-item-456"
    assert fake_state.is_generating is False
    assert fake_state.generation_complete is True
    assert "Vertex quota exceeded" in fake_state.snackbar_message


def test_generate_image_skips_thought_draft_inline_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Skip thought-part draft images while keeping thought text on the final image."""
    parts = [
        SimpleNamespace(thought=True, text="Drafting layout.", inline_data=None),
        SimpleNamespace(
            thought=True,
            text=None,
            inline_data=SimpleNamespace(data=b"draft-1k", mime_type="image/png"),
        ),
        SimpleNamespace(thought=True, text=" Refining details.", inline_data=None),
        SimpleNamespace(thought=False, text="Final caption", inline_data=None),
        SimpleNamespace(
            thought=False,
            text=None,
            inline_data=SimpleNamespace(data=b"final-4k", mime_type="image/png"),
        ),
    ]
    fake_response = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                grounding_metadata=None,
                content=SimpleNamespace(parts=parts),
            ),
        ],
    )
    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = fake_response

    uploads: list[tuple[str, str, bytes]] = []

    def fake_store_to_gcs(
        *,
        folder: str,
        file_name: str,
        mime_type: str,
        contents: bytes,
    ) -> str:
        uploads.append((file_name, mime_type, contents))
        return f"gs://bucket/{folder}/{file_name}"

    monkeypatch.setattr(gemini_mod.GeminiModelSetup, "init", lambda **_kw: fake_client)
    monkeypatch.setattr(gemini_mod, "store_to_gcs", fake_store_to_gcs)
    monkeypatch.setattr(
        gemini_mod,
        "track_model_call",
        lambda **_kw: nullcontext({"billing_units": {}}),
    )
    monkeypatch.setattr(gemini_mod, "_extract_usage_metadata", lambda _resp: {})

    gcs_uris, _, captions, _, thoughts = (
        gemini_mod.generate_image_from_prompt_and_images(
            prompt="A mountain sunrise",
            images=[],
            aspect_ratio="16:9",
            image_size="4K",
            include_thoughts=True,
            model_name="gemini-nano-banana-2.1",
        )
    )

    assert len(uploads) == 1
    assert uploads[0][0].endswith("_4.png")
    assert uploads[0][1] == "image/png"
    assert uploads[0][2] == b"final-4k"
    assert len(gcs_uris) == 1
    assert gcs_uris[0].endswith("_4.png")
    assert captions == ["Final caption"]
    assert thoughts == ["Drafting layout. Refining details."]


def test_generate_image_thought_only_inline_data_returns_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Return no URIs and do not upload when only a thought draft image is emitted."""
    parts = [
        SimpleNamespace(
            thought=True,
            text="Abandoned draft",
            inline_data=SimpleNamespace(data=b"draft-1k", mime_type="image/png"),
        ),
    ]
    fake_response = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                grounding_metadata=None,
                content=SimpleNamespace(parts=parts),
            ),
        ],
    )
    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = fake_response
    store_mock = MagicMock()

    monkeypatch.setattr(gemini_mod.GeminiModelSetup, "init", lambda **_kw: fake_client)
    monkeypatch.setattr(gemini_mod, "store_to_gcs", store_mock)
    monkeypatch.setattr(
        gemini_mod,
        "track_model_call",
        lambda **_kw: nullcontext({"billing_units": {}}),
    )
    monkeypatch.setattr(gemini_mod, "_extract_usage_metadata", lambda _resp: {})

    gcs_uris, _, captions, _, thoughts = (
        gemini_mod.generate_image_from_prompt_and_images(
            prompt="A mountain sunrise",
            images=[],
            aspect_ratio="16:9",
            model_name="gemini-3-pro-image",
        )
    )

    store_mock.assert_not_called()
    assert gcs_uris == []
    assert captions == []
    assert thoughts == []


def test_generate_image_nb3_custom_dimensions_mime_and_thinking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify NB3 custom WxH omits aspect_ratio, sets JPEG ext, and uses native thinking_level."""
    buf = io.BytesIO()
    Image.new("RGB", (2048, 1024), color=(20, 40, 60)).save(buf, format="JPEG")
    jpeg_bytes = buf.getvalue()

    parts = [
        SimpleNamespace(
            thought=False,
            text=None,
            inline_data=SimpleNamespace(data=jpeg_bytes, mime_type="image/jpeg"),
        ),
    ]
    fake_response = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                grounding_metadata=None,
                content=SimpleNamespace(parts=parts),
            ),
        ],
    )
    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = fake_response

    uploads: list[tuple[str, str, str, int]] = []

    def fake_store_to_gcs(
        *,
        folder: str,
        file_name: str,
        mime_type: str,
        contents: bytes,
    ) -> str:
        uploads.append((folder, file_name, mime_type, len(contents)))
        return f"gs://bucket/{folder}/{file_name}"

    monkeypatch.setattr(gemini_mod.GeminiModelSetup, "init", lambda **_kw: fake_client)
    monkeypatch.setattr(gemini_mod, "store_to_gcs", fake_store_to_gcs)
    monkeypatch.setattr(
        gemini_mod,
        "track_model_call",
        lambda **_kw: nullcontext({"billing_units": {}}),
    )
    monkeypatch.setattr(gemini_mod, "_extract_usage_metadata", lambda _resp: {})

    meta: dict[str, object] = {}
    gcs_uris, _, _, _, _ = gemini_mod.generate_image_from_prompt_and_images(
        prompt="Wide coastal panorama",
        images=["gs://bucket/ref.jpg"],
        aspect_ratio="16:9",
        image_size="1536x768",
        thinking_level="MEDIUM",
        include_thoughts=False,
        output_mime_type="image/jpeg",
        model_name="gemini-nano-banana-3",
        metadata_out=meta,
    )

    call_kwargs = fake_client.models.generate_content.call_args.kwargs
    gen_cfg = call_kwargs["config"]
    assert gen_cfg.image_config.image_size == "1536x768"
    assert gen_cfg.image_config.aspect_ratio is None
    assert gen_cfg.image_config.output_mime_type == "image/jpeg"
    assert gen_cfg.thinking_config is not None
    assert gen_cfg.thinking_config.thinking_level == gemini_mod.types.ThinkingLevel.MEDIUM
    assert gen_cfg.thinking_config.include_thoughts is None

    # Input image MIME inferred accurately from .jpg
    sent_parts = call_kwargs["contents"][0].parts
    assert sent_parts[1].file_data.mime_type == "image/jpeg"

    # Saved with real .jpg extension + thumbnail generated for >1536px asset
    assert len(gcs_uris) == 1
    assert gcs_uris[0].endswith(".jpg")
    assert len(uploads) == 2
    assert uploads[0][2] == "image/jpeg"
    assert uploads[1][0].endswith("/thumbnails")
    assert meta["mime_types"] == ["image/jpeg"]
    assert meta["resolutions"] == ["2048x1024"]
    assert meta["thumbnail_uris"][0] is not None


def test_generate_image_nb3_rejects_9_21_and_low_thinking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify NB3 falls back unsupported 9:21 aspect_ratio to 1:1 and omits unsupported LOW thinking."""
    fake_response = SimpleNamespace(candidates=[])
    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = fake_response

    monkeypatch.setattr(gemini_mod.GeminiModelSetup, "init", lambda **_kw: fake_client)
    monkeypatch.setattr(
        gemini_mod,
        "track_model_call",
        lambda **_kw: nullcontext({"billing_units": {}}),
    )
    monkeypatch.setattr(gemini_mod, "_extract_usage_metadata", lambda _resp: {})

    gemini_mod.generate_image_from_prompt_and_images(
        prompt="Tall tower",
        images=[],
        aspect_ratio="9:21",
        image_size="8K",
        thinking_level="LOW",
        include_thoughts=False,
        model_name="gemini-nano-banana-3",
    )

    gen_cfg = fake_client.models.generate_content.call_args.kwargs["config"]
    assert gen_cfg.image_config.aspect_ratio == "1:1"
    assert gen_cfg.image_config.image_size == "8K"
    assert gen_cfg.thinking_config is None


def test_pages_default_to_nano_banana_3_and_clamp_on_model_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify both /nano-banana and /banana-studio default to NB3 and clamp invalid options on switch."""
    import pages.banana_studio as studio_mod
    import pages.gemini_image_generation as page_mod
    from components.gemini_image.events import get_on_model_select
    from components.gemini_image.gallery import _extract_grounding_links

    assert page_mod.PageState().selected_model == "gemini-nano-banana-3"
    assert studio_mod.PageState().selected_model == "gemini-nano-banana-3"

    # Simulate switching from NB2.1 (9:21, 4K) -> NB3 (9:21 unsupported -> 1:1, 4K kept)
    state = page_mod.PageState(
        selected_model="gemini-nano-banana-2.1",
        aspect_ratio="9:21",
        image_size="4K",
        use_custom_dimensions=True,
        thinking_level="MEDIUM",
    )
    monkeypatch.setattr("components.gemini_image.events.me.state", lambda _cls: state)
    handler = get_on_model_select(page_mod.PageState)

    handler(SimpleNamespace(key="", value="gemini-nano-banana-3"))
    assert state.selected_model == "gemini-nano-banana-3"
    assert state.aspect_ratio == "1:1"
    assert state.image_size == "4K"
    assert state.use_custom_dimensions is True
    assert state.thinking_level == "MEDIUM"

    # Switching from NB3 (8K, custom dims, MEDIUM) -> NB2.1 clamps 8K -> 1K, custom -> False, MEDIUM -> HIGH
    state.image_size = "8K"
    handler(SimpleNamespace(key="", value="gemini-nano-banana-2.1"))
    assert state.selected_model == "gemini-nano-banana-2.1"
    assert state.image_size == "1K"
    assert state.use_custom_dimensions is False
    assert state.thinking_level == "HIGH"

    # Verify grounding link extraction handles real google-genai grounding_chunks shape
    links = _extract_grounding_links(
        {
            "grounding_chunks": [
                {"web": {"title": "Weather", "uri": "https://example.com/weather"}},
            ],
        },
    )
    assert links == [("Weather", "https://example.com/weather")]


def _make_png_bytes(size: tuple[int, int], *, transparent: bool) -> bytes:
    """Create a minimal in-memory PNG (RGBA with transparent corners or opaque RGB)."""
    buf = io.BytesIO()
    if transparent:
        img = Image.new("RGBA", size, color=(0, 0, 0, 0))
        img.putpixel((size[0] // 2, size[1] // 2), (255, 200, 0, 255))
    else:
        img = Image.new("RGB", size, color=(30, 60, 90))
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_nb3_interaction_request_builder_modes_and_validation() -> None:
    """Verify NB3 Interactions request shapes for transparent, custom WxH, and upscale."""
    nb3_cfg = get_gemini_image_model_config("gemini-nano-banana-3")
    assert nb3_cfg is not None

    # 1. Transparent background + grounding + thinking + media part types
    req = gemini_mod._build_nb3_interaction_request(
        model_name=nb3_cfg.model_name,
        model_cfg=nb3_cfg,
        prompt="A yellow rubber duck sticker",
        images=["gs://b/ref.png", "gs://b/clip.mp4", "gs://b/spec.pdf"],
        aspect_ratio="16:9",
        image_size="1536x768",
        output_mime_type="",
        background="transparent",
        use_search=True,
        use_image_search=True,
        thinking_level="MEDIUM",
        include_thoughts=True,
        previous_interaction_id="v1_prev",
        store_interaction=True,
    )
    assert req["model"] == "gemini-nano-banana-3"
    assert req["store"] is True
    assert req["previous_interaction_id"] == "v1_prev"
    content = req["input"][0]["content"]
    assert [p["type"] for p in content] == ["image", "video", "document", "text"]
    assert req["response_format"][0] == {"type": "text"}
    img_fmt = req["response_format"][1]
    assert img_fmt["mime_type"] == "image/png"
    assert img_fmt["background"] == "transparent"
    assert "aspect_ratio" not in img_fmt
    assert "image_size" not in img_fmt
    assert "generation_config" not in req
    eb_gen = req["extra_body"]["generation_config"]
    assert eb_gen["image_config"] == {"image_size": "1536x768"}
    assert eb_gen["thinking_level"] == "medium"
    assert eb_gen["thinking_summaries"] == "auto"
    assert req["tools"] == [
        {"type": "google_search", "search_types": ["web_search", "image_search"]},
    ]

    # Transparent + JPEG must fail fast.
    with pytest.raises(GenerationError, match="PNG"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="Duck",
            images=[],
            output_mime_type="image/jpeg",
            background="transparent",
        )

    # 2. Native Upscale: image-only response_format (no text), no prompt, store=False
    up_req = gemini_mod._build_nb3_interaction_request(
        model_name=nb3_cfg.model_name,
        model_cfg=nb3_cfg,
        prompt="ignored prompt",
        images=["gs://b/small.png"],
        aspect_ratio="16:9",
        image_size="1K",
        output_mime_type="image/png",
        background="transparent",
        task="upscale",
        store_interaction=True,
    )
    assert up_req["store"] is False
    assert up_req["input"] == [
        {
            "type": "user_input",
            "content": [
                {"type": "image", "mime_type": "image/png", "uri": "gs://b/small.png"},
            ],
        },
    ]
    assert up_req["response_format"] == [
        {"type": "image", "image_size": "4K", "mime_type": "image/png"},
    ]
    assert "generation_config" not in up_req
    assert up_req["extra_body"] == {
        "generation_config": {"image_config": {"task": "upscale"}},
    }
    assert "previous_interaction_id" not in up_req
    assert "tools" not in up_req

    # Upscale validation guards
    with pytest.raises(GenerationError, match="input image"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="",
            images=[],
            task="upscale",
        )
    with pytest.raises(GenerationError, match="previous_interaction_id"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="",
            images=["gs://b/small.png"],
            task="upscale",
            previous_interaction_id="v1_prev",
        )


def test_nb3_interactions_routing_parse_alpha_thoughts_and_grounding(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify NB3 Interactions execution decodes alpha PNG, thoughts, search, and interaction ID."""
    rgba_bytes = _make_png_bytes((2048, 2048), transparent=True)
    fake_interaction = SimpleNamespace(
        model_dump=lambda: {
            "id": "v1_interaction_abc",
            "status": "completed",
            "usage": {
                "total_input_tokens": 120,
                "total_output_tokens": 350,
                "total_tokens": 470,
                "total_thought_tokens": 40,
            },
            "steps": [
                {
                    "type": "thought",
                    "summary": [{"type": "text", "text": "**Planning sticker edges**\n"}],
                },
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "image",
                            "mime_type": "image/png",
                            "data": base64.b64encode(rgba_bytes).decode("ascii"),
                        },
                    ],
                },
                {
                    "type": "google_search_call",
                    "arguments": {"queries": ["Seattle weather"]},
                },
                {
                    "type": "google_search_result",
                    "result": [
                        {
                            "search_suggestions": "<div>chips</div>",
                            "title": "Weather",
                            "url": "https://example.com/weather",
                        },
                    ],
                },
            ],
        },
    )

    fake_client = MagicMock()
    fake_client.interactions.create.return_value = fake_interaction
    uploads: list[tuple[str, str, str]] = []

    def fake_store_to_gcs(
        *,
        folder: str,
        file_name: str,
        mime_type: str,
        contents: bytes,
    ) -> str:
        uploads.append((folder, file_name, mime_type))
        return f"gs://bucket/{folder}/{file_name}"

    monkeypatch.setattr(
        gemini_mod,
        "_get_nb3_interactions_client",
        lambda _loc=None: fake_client,
    )
    monkeypatch.setattr(gemini_mod, "store_to_gcs", fake_store_to_gcs)
    monkeypatch.setattr(
        gemini_mod,
        "track_model_call",
        lambda **_kw: nullcontext({"billing_units": {}, "details": {}}),
    )

    meta: dict[str, object] = {}
    gcs_uris, _, captions, grounding_info, thoughts = (
        gemini_mod.generate_image_from_prompt_and_images(
            prompt="Rubber duck sticker",
            images=[],
            aspect_ratio="1:1",
            image_size="2K",
            use_search=True,
            thinking_level="HIGH",
            include_thoughts=True,
            model_name="gemini-nano-banana-3",
            output_mime_type="image/png",
            background="transparent",
            store_interaction=True,
            metadata_out=meta,
        )
    )

    create_kwargs = fake_client.interactions.create.call_args.kwargs
    assert create_kwargs["extra_headers"] == {"Api-Revision": INTERACTIONS_API_REVISION}
    assert create_kwargs["store"] is True
    assert len(gcs_uris) == 1
    assert gcs_uris[0].endswith(".png")
    # High-res RGBA PNG produces an RGBA PNG thumbnail (preserving transparency).
    assert len(uploads) == 2
    assert uploads[1][0].endswith("/thumbnails")
    assert uploads[1][2] == "image/png"
    assert meta["interaction_id"] == "v1_interaction_abc"
    assert meta["has_alpha"] == [True]
    assert meta["resolutions"] == ["2048x2048"]
    assert captions == [""]
    assert thoughts == ["**Planning sticker edges**"]
    assert grounding_info is not None
    assert grounding_info["search_entry_point"] == {"rendered_content": "<div>chips</div>"}
    assert grounding_info["grounding_chunks"] == [
        {"web": {"title": "Weather", "uri": "https://example.com/weather"}},
    ]
    assert grounding_info["web_search_queries"] == ["Seattle weather"]

    # Failed interaction status raises GenerationError.
    with pytest.raises(GenerationError, match="boom"):
        gemini_mod._parse_nb3_interaction_response(
            {"id": "v1_err", "status": "failed", "error": {"message": "boom"}},
        )


def test_nb3_phase2_events_chaining_upscale_and_library_pills(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Phase 2 UI handlers, stateful chaining, upscale flow, and Library pills."""
    import pages.banana_studio as studio_mod
    import pages.gemini_image_generation as page_mod
    from common.metadata import MediaItem
    from components.gemini_image.events import (
        get_on_background_change,
        get_on_model_select,
        get_on_nb_mode_change,
        get_on_output_mime_type_change,
    )
    from components.media_tile.media_tile import get_pills_for_item

    state = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        output_mime_type="image/jpeg",
        image_size="1K",
        use_custom_dimensions=True,
    )
    monkeypatch.setattr("components.gemini_image.events.me.state", lambda _cls: state)

    # Background -> transparent auto-locks PNG; attempting JPEG stays PNG.
    get_on_background_change(page_mod.PageState)(SimpleNamespace(value="transparent"))
    assert state.background == "transparent"
    assert state.output_mime_type == "image/png"
    get_on_output_mime_type_change(page_mod.PageState)(
        SimpleNamespace(value="image/jpeg"),
    )
    assert state.output_mime_type == "image/png"

    # Switching to Upscale clamps 1K -> 4K, disables custom dims, clears chain.
    state.active_interaction_id = "v1_turn1"
    state.chain_turn_count = 1
    state.is_chained_followup = True
    get_on_nb_mode_change(page_mod.PageState)(SimpleNamespace(value="upscale"))
    assert state.nb_mode == "upscale"
    assert state.image_size == "4K"
    assert state.use_custom_dimensions is False
    assert state.active_interaction_id == ""
    assert state.chain_turn_count == 0
    assert state.is_chained_followup is False

    # Switching model to NB2.1 resets nb_mode & background.
    get_on_model_select(page_mod.PageState)(
        SimpleNamespace(key="", value="gemini-nano-banana-2.1"),
    )
    assert state.nb_mode == "generate"
    assert state.background == "auto"

    # End-to-end stateful Turn 1 -> Continue -> Turn 2 on /nano-banana
    nb3_state = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        background="transparent",
        output_mime_type="image/png",
    )
    fake_app_state = SimpleNamespace(user_email="tester@example.com", theme_mode="light")
    monkeypatch.setattr(
        page_mod.me,
        "state",
        lambda cls: nb3_state if cls is page_mod.PageState else fake_app_state,
    )
    persisted: list[MediaItem] = []
    monkeypatch.setattr(
        page_mod,
        "add_media_item_to_firestore",
        lambda item: (setattr(item, "id", f"doc-{len(persisted) + 1}"), persisted.append(item)),
    )
    monkeypatch.setattr(page_mod, "create_display_url", lambda uri: f"/media/{uri[5:]}")
    monkeypatch.setattr(page_mod.c2pa_service, "read_manifest", lambda _uri: None)
    monkeypatch.setattr(page_mod, "show_snackbar", lambda _s, _m: iter([None]))

    captured_calls: list[dict[str, object]] = []

    def fake_generate(**kwargs: object):
        captured_calls.append(kwargs)
        turn = len(captured_calls)
        meta = kwargs["metadata_out"]
        assert isinstance(meta, dict)
        meta["mime_types"] = ["image/png"]
        meta["resolutions"] = ["1024x1024"]
        meta["thumbnail_uris"] = [None]
        meta["has_alpha"] = [True]
        meta["interaction_id"] = f"v1_turn_{turn}"
        return [f"gs://bucket/out_{turn}.png"], 1.2, [""], None, [""]

    monkeypatch.setattr(page_mod, "generate_image_from_prompt_and_images", fake_generate)

    # Turn 1
    list(page_mod._generate_and_save("A sticker", []))
    assert captured_calls[0]["store_interaction"] is True
    assert captured_calls[0]["previous_interaction_id"] is None
    assert captured_calls[0]["background"] == "transparent"
    assert nb3_state.active_interaction_id == "v1_turn_1"
    assert nb3_state.chain_turn_count == 1
    assert nb3_state.generated_has_alpha is True
    assert persisted[0].interaction_id == "v1_turn_1"
    assert persisted[0].background == "transparent"
    assert persisted[0].has_alpha is True

    # Click Continue -> stateful chained follow-up (does not re-upload prior image)
    list(page_mod.on_continue_click(SimpleNamespace()))
    assert nb3_state.is_chained_followup is True
    assert nb3_state.uploaded_image_gcs_uris == []
    assert nb3_state.active_interaction_id == "v1_turn_1"

    # Turn 2 passes previous_interaction_id
    list(page_mod._generate_and_save("Add sunglasses", []))
    assert captured_calls[1]["previous_interaction_id"] == "v1_turn_1"
    assert captured_calls[1]["store_interaction"] is True
    assert nb3_state.active_interaction_id == "v1_turn_2"
    assert nb3_state.chain_turn_count == 2
    assert nb3_state.is_chained_followup is False

    # Click Upscale in Actions -> switches to upscale mode pre-loaded with output
    list(page_mod.on_upscale_selected_click(SimpleNamespace()))
    assert nb3_state.nb_mode == "upscale"
    assert nb3_state.image_size == "4K"
    assert nb3_state.uploaded_image_gcs_uris == ["gs://bucket/out_2.png"]
    assert nb3_state.active_interaction_id == ""

    # /banana-studio defaults expose background & preview_backdrop
    studio_state = studio_mod.PageState()
    assert studio_state.background == "auto"
    assert studio_state.preview_backdrop == "checkerboard"
    assert studio_state.generated_has_alpha is False

    # Library pills include Transparent for alpha items
    pills_json = get_pills_for_item(persisted[0], "/media/bucket/out_1.png")
    assert '"Transparent"' in pills_json


def test_nb3_svg_layering_request_builder_and_wire_serialization() -> None:
    """Verify task='svg_layering' request shape, guards, and google-genai extra_body preservation."""
    nb3_cfg = get_gemini_image_model_config("gemini-nano-banana-3")
    assert nb3_cfg is not None

    req = gemini_mod._build_nb3_interaction_request(
        model_name=nb3_cfg.model_name,
        model_cfg=nb3_cfg,
        prompt="Flat geometric vector badge of a golden rocket with separate layers",
        images=["gs://b/style_ref.png"],
        aspect_ratio="4:3",
        image_size="2K",
        output_mime_type="image/jpeg",
        background="transparent",
        task="svg_layering",
        thinking_level="",
        include_thoughts=True,
        store_interaction=True,
    )
    assert req["model"] == "gemini-nano-banana-3"
    assert req["store"] is False
    assert "previous_interaction_id" not in req
    assert "generation_config" not in req
    assert req["response_format"] == [
        {"type": "text"},
        {"type": "image", "aspect_ratio": "4:3", "image_size": "2K"},
    ]
    assert req["extra_body"] == {
        "generation_config": {
            "image_config": {"task": "svg_layering"},
            "thinking_level": "high",
            "thinking_summaries": "auto",
        },
    }
    content = req["input"][0]["content"]
    assert [p["type"] for p in content] == ["image", "text"]

    # 8K is omitted for svg_layering (1K/2K/4K only), and explicit MINIMAL is respected.
    req_min = gemini_mod._build_nb3_interaction_request(
        model_name=nb3_cfg.model_name,
        model_cfg=nb3_cfg,
        prompt="Simple sun icon",
        images=[],
        aspect_ratio="1:1",
        image_size="8K",
        task="svg_layering",
        thinking_level="MINIMAL",
    )
    assert req_min["response_format"] == [
        {"type": "text"},
        {"type": "image", "aspect_ratio": "1:1"},
    ]
    assert req_min["extra_body"]["generation_config"]["thinking_level"] == "minimal"

    # Validation guards for task='svg_layering' and unsupported tasks/models.
    with pytest.raises(GenerationError, match="prompt"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="   ",
            images=[],
            task="svg_layering",
        )
    with pytest.raises(GenerationError, match="previous_interaction_id"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="Vector icon",
            images=[],
            task="svg_layering",
            previous_interaction_id="v1_prev",
        )
    with pytest.raises(GenerationError, match="Unsupported"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="Vector icon",
            images=[],
            task="unknown_task",
        )
    with pytest.raises(GenerationError, match="not supported by model"):
        gemini_mod.generate_image_from_prompt_and_images(
            prompt="Vector icon",
            images=[],
            aspect_ratio="1:1",
            model_name="gemini-nano-banana-2.1",
            task="svg_layering",
        )

    # Regression check against google-genai 2.22.0 ImageConfig.serialize_model():
    # Verify extra_body merges generation_config.image_config.task onto the JSON wire body.
    from google.genai._gaos import models as gaos_models
    from google.genai._gaos import utils as gaos_utils

    for task_name, built in [
        ("svg_layering", req),
        (
            "upscale",
            gemini_mod._build_nb3_interaction_request(
                model_name=nb3_cfg.model_name,
                model_cfg=nb3_cfg,
                prompt="",
                images=["gs://b/in.png"],
                image_size="4K",
                task="upscale",
            ),
        ),
    ]:
        body_kwargs = {k: v for k, v in built.items() if k != "extra_body"}
        unmarshaled = gaos_utils.unmarshal(
            {"body": body_kwargs},
            gaos_models.CreateInteractionRequest,
        )
        serialized = gaos_utils.serialize_request_body(
            unmarshaled.body,
            False,
            False,
            "json",
            gaos_models.CreateInteractionRequestBody,
            extra_body=built["extra_body"],
        )
        wire = json.loads(serialized.content)
        assert wire["generation_config"]["image_config"]["task"] == task_name


def test_nb3_svg_layering_multi_step_parse_partition_and_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify multi-step svg_layering partitions PNG preview vs SVG download + layer count."""
    svg_bytes = (
        b'<?xml version="1.0" encoding="UTF-8"?>\n'
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
        b'<g id="layer-background"><rect width="1024" height="1024" fill="#fff"/></g>'
        b'<g id="layer-rocket"><circle cx="512" cy="512" r="200" fill="#f5a623"/></g>'
        b'<g id="layer-text"><text x="100" y="900">LAUNCH</text></g>'
        b"</svg>"
    )
    png_bytes = _make_png_bytes((1024, 1024), transparent=False)

    # Mirrors exact live 5-step NB3 svg_layering wire response (SVG emitted before PNG).
    fake_interaction = SimpleNamespace(
        model_dump=lambda: {
            "id": "v1_svg_123",
            "status": "completed",
            "usage": {"total_input_tokens": 200, "total_output_tokens": 900},
            "steps": [
                {"type": "processing_call", "name": "svg_composer", "text": "internal"},
                {"type": "processing_result", "text": "ok"},
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "image",
                            "mime_type": "image/svg+xml",
                            "data": base64.b64encode(svg_bytes).decode("ascii"),
                        },
                    ],
                },
                {
                    "type": "thought",
                    "summary": [{"type": "text", "text": "Layered 3 vector groups."}],
                },
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "image",
                            "mime_type": "image/png",
                            "data": base64.b64encode(png_bytes).decode("ascii"),
                        },
                    ],
                },
            ],
        },
    )

    fake_client = MagicMock()
    fake_client.interactions.create.return_value = fake_interaction
    uploads: list[tuple[str, str, str]] = []

    def fake_store_to_gcs(
        *,
        folder: str,
        file_name: str,
        mime_type: str,
        contents: bytes,
    ) -> str:
        uploads.append((folder, file_name, mime_type))
        return f"gs://bucket/{folder}/{file_name}"

    monkeypatch.setattr(
        gemini_mod,
        "_get_nb3_interactions_client",
        lambda _loc=None: fake_client,
    )
    monkeypatch.setattr(gemini_mod, "store_to_gcs", fake_store_to_gcs)
    monkeypatch.setattr(
        gemini_mod,
        "track_model_call",
        lambda **_kw: nullcontext({"billing_units": {}, "details": {}}),
    )

    meta: dict[str, object] = {}
    gcs_uris, _, captions, _, thoughts = gemini_mod.generate_image_from_prompt_and_images(
        prompt="Layered vector rocket badge",
        images=[],
        aspect_ratio="1:1",
        image_size="1K",
        model_name="gemini-nano-banana-3",
        task="svg_layering",
        include_thoughts=True,
        metadata_out=meta,
    )

    # Raster PNG preview is returned in gcs_uris; SVG is stored separately in metadata_out.
    assert len(gcs_uris) == 1
    assert gcs_uris[0].endswith(".png")
    assert all(not u.endswith(".svg") for u in gcs_uris)
    assert len(meta["svg_uris"]) == 1
    assert meta["svg_uris"][0].endswith(".svg")
    assert meta["svg_layer_counts"] == [3]
    assert meta["resolutions"] == ["1024x1024"]
    assert thoughts == ["Layered 3 vector groups."]
    assert captions == [""]
    assert any(m == "image/svg+xml" and f.endswith(".svg") for _, f, m in uploads)
    assert any(m == "image/png" and f.endswith(".png") for _, f, m in uploads)

    # SVG-only fallback (no composite PNG returned): gcs_uris stays empty, svg_uris populated.
    svg_only_interaction = SimpleNamespace(
        model_dump=lambda: {
            "id": "v1_svg_only",
            "status": "completed",
            "steps": [
                {
                    "type": "thought",
                    "summary": [{"type": "text", "text": "Pure vector output."}],
                },
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "image",
                            "mime_type": "image/svg+xml",
                            "data": base64.b64encode(
                                b"<svg><g><rect/></g><g><circle/></g></svg>",
                            ).decode("ascii"),
                        },
                    ],
                },
            ],
        },
    )
    fake_client.interactions.create.return_value = svg_only_interaction
    meta_only: dict[str, object] = {}
    gcs_only, _, _, _, thoughts_only = gemini_mod.generate_image_from_prompt_and_images(
        prompt="Minimal icon",
        images=[],
        aspect_ratio="1:1",
        model_name="gemini-nano-banana-3",
        task="svg_layering",
        metadata_out=meta_only,
    )
    assert gcs_only == []
    assert len(meta_only["svg_uris"]) == 1
    assert meta_only["svg_uris"][0].endswith(".svg")
    assert meta_only["svg_layer_counts"] == [2]
    assert thoughts_only == ["Pure vector output."]


def test_nb3_phase3_svg_ui_persistence_and_library_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Layered SVG mode events, /nano-banana persistence, MediaItem hydration, and Library guards."""
    import pages.gemini_image_generation as page_mod
    import pages.library_v2 as lib_mod
    from common.metadata import MediaItem, _create_media_item_from_dict
    from components.gemini_image.events import get_on_nb_mode_change
    from components.media_tile.media_tile import get_pills_for_item

    # 1. Mode toggle -> svg_layering clamps 8K -> 1K, resets custom dims/background/chain.
    ev_state = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        image_size="8K",
        use_custom_dimensions=True,
        background="transparent",
        active_interaction_id="v1_old",
        chain_turn_count=2,
        is_chained_followup=True,
    )
    monkeypatch.setattr("components.gemini_image.events.me.state", lambda _cls: ev_state)
    get_on_nb_mode_change(page_mod.PageState)(SimpleNamespace(value="svg_layering"))
    assert ev_state.nb_mode == "svg_layering"
    assert ev_state.image_size == "1K"
    assert ev_state.use_custom_dimensions is False
    assert ev_state.background == "auto"
    assert ev_state.active_interaction_id == ""
    assert ev_state.chain_turn_count == 0
    assert ev_state.is_chained_followup is False

    # 2. /nano-banana _generate_and_save in svg_layering mode
    svg_state = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="svg_layering",
        aspect_ratio="1:1",
        image_size="2K",
        thinking_level="HIGH",
        include_thoughts=True,
    )
    fake_app_state = SimpleNamespace(user_email="designer@example.com", theme_mode="light")
    monkeypatch.setattr(
        page_mod.me,
        "state",
        lambda cls: svg_state if cls is page_mod.PageState else fake_app_state,
    )
    persisted: list[MediaItem] = []
    monkeypatch.setattr(
        page_mod,
        "add_media_item_to_firestore",
        lambda item: (setattr(item, "id", f"svg-doc-{len(persisted) + 1}"), persisted.append(item)),
    )
    monkeypatch.setattr(page_mod, "create_display_url", lambda uri: f"/media/{uri[5:]}")
    monkeypatch.setattr(page_mod.c2pa_service, "read_manifest", lambda _uri: None)
    snackbars: list[str] = []
    monkeypatch.setattr(
        page_mod,
        "show_snackbar",
        lambda _s, msg: (snackbars.append(msg), iter([None]))[1],
    )

    # Empty prompt in svg_layering mode must warn and not call model.
    generate_called = False

    def fake_svg_generate(**kwargs: object):
        nonlocal generate_called
        generate_called = True
        assert kwargs["task"] == "svg_layering"
        assert kwargs["store_interaction"] is False
        assert kwargs["previous_interaction_id"] is None
        meta = kwargs["metadata_out"]
        assert isinstance(meta, dict)
        meta["mime_types"] = ["image/png"]
        meta["resolutions"] = ["1024x1024"]
        meta["thumbnail_uris"] = [None]
        meta["has_alpha"] = [False]
        meta["svg_uris"] = ["gs://bucket/gemini_image_generations/gemini_svg_1.svg"]
        meta["svg_layer_counts"] = [5]
        meta["interaction_id"] = "v1_svg_turn"
        return (
            ["gs://bucket/gemini_image_generations/gemini_svg_1.png"],
            4.2,
            [""],
            None,
            ["Planned 5 layers"],
        )

    monkeypatch.setattr(page_mod, "generate_image_from_prompt_and_images", fake_svg_generate)

    list(page_mod._generate_and_save("   ", []))
    assert generate_called is False
    assert any("prompt" in msg.lower() for msg in snackbars)

    # Valid prompt saves paired PNG preview + svg_uri + svg_layer_count
    list(page_mod._generate_and_save("Minimalist geometric mountain logo", []))
    assert generate_called is True
    assert svg_state.generated_svg_uri == "gs://bucket/gemini_image_generations/gemini_svg_1.svg"
    assert svg_state.generated_svg_layer_count == 5
    assert svg_state.generated_gcs_uris == ["gs://bucket/gemini_image_generations/gemini_svg_1.png"]
    assert svg_state.active_interaction_id == ""
    assert len(persisted) == 1
    saved = persisted[0]
    assert saved.mode == "svg_layering"
    assert saved.svg_uri == "gs://bucket/gemini_image_generations/gemini_svg_1.svg"
    assert saved.svg_layer_count == 5
    assert saved.gcs_uris == ["gs://bucket/gemini_image_generations/gemini_svg_1.png"]

    # 3. MediaItem Firestore hydration preserves svg_uri and svg_layer_count
    hydrated = _create_media_item_from_dict(
        "doc-svg",
        {
            "mime_type": "image/png",
            "gcs_uris": ["gs://bucket/preview.png"],
            "svg_uri": "gs://bucket/layered.svg",
            "svg_layer_count": 5,
            "mode": "svg_layering",
        },
    )
    assert hydrated.svg_uri == "gs://bucket/layered.svg"
    assert hydrated.svg_layer_count == 5

    # 4. Library tile pills surface "Layered SVG" for both paired and SVG-only items
    paired_pills = get_pills_for_item(hydrated, "/media/bucket/preview.png")
    assert '"Layered SVG"' in paired_pills
    svg_only_item = MediaItem(
        id="svg-only",
        mime_type="image/svg+xml",
        svg_uri="gs://bucket/only.svg",
    )
    svg_only_pills = get_pills_for_item(svg_only_item, "")
    assert '"Layered SVG"' in svg_only_pills

    # 5. Library v2 server-side downstream action guards block .svg URLs
    nav_calls: list[tuple[object, object]] = []
    monkeypatch.setattr(
        lib_mod.me,
        "navigate",
        lambda *args, **kwargs: nav_calls.append((args, kwargs)),
    )
    monkeypatch.setattr(
        lib_mod.me,
        "state",
        lambda _cls: SimpleNamespace(current_page="/library_v2", session_id="s1"),
    )
    monkeypatch.setattr(lib_mod, "log_ui_click", lambda **_kw: None)

    lib_mod.handle_edit_click(SimpleNamespace(value={"url": "/media/bucket/layered.svg"}))
    list(lib_mod.on_veo_click(SimpleNamespace(value={"url": "/media/bucket/layered.svg"})))
    list(lib_mod.on_omni_click(SimpleNamespace(value={"url": "/media/bucket/layered.svg"})))
    assert nav_calls == []

    # Raster PNG URLs still navigate normally.
    lib_mod.handle_edit_click(SimpleNamespace(value={"url": "/media/bucket/preview.png"}))
    assert len(nav_calls) == 1
