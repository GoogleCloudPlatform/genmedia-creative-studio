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

import ast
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
    assert by_short.supports_mask_edit is True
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
    import components.gemini_image.generation as gen_mod
    import pages.gemini_image_generation as page_mod
    from common.metadata import MediaItem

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

    persisted_items: list[MediaItem] = []

    def fake_add_to_firestore(item: MediaItem) -> None:
        item.id = "failed-item-456"
        persisted_items.append(item)

    def fake_generate(**_kwargs: object) -> NoReturn:
        msg = "Vertex quota exceeded"
        raise RuntimeError(msg)

    def fake_snackbar(state: page_mod.PageState, message: str) -> object:
        state.snackbar_message = message
        state.show_snackbar = True
        yield

    monkeypatch.setattr(gen_mod.me, "state", fake_me_state)
    monkeypatch.setattr(gen_mod, "add_media_item_to_firestore", fake_add_to_firestore)
    monkeypatch.setattr(
        gen_mod,
        "generate_image_from_prompt_and_images",
        fake_generate,
    )
    monkeypatch.setattr(gen_mod, "show_snackbar", fake_snackbar)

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
    import components.gemini_image.generation as gen_mod
    import components.gemini_image.page_handlers as handlers_mod

    nb3_state = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        background="transparent",
        output_mime_type="image/png",
    )
    fake_app_state = SimpleNamespace(user_email="tester@example.com", theme_mode="light")
    monkeypatch.setattr(
        gen_mod.me,
        "state",
        lambda cls: nb3_state if cls is page_mod.PageState else fake_app_state,
    )
    persisted: list[MediaItem] = []
    monkeypatch.setattr(
        gen_mod,
        "add_media_item_to_firestore",
        lambda item: (setattr(item, "id", f"doc-{len(persisted) + 1}"), persisted.append(item)),
    )
    monkeypatch.setattr(gen_mod, "create_display_url", lambda uri: f"/media/{uri[5:]}")
    monkeypatch.setattr(handlers_mod, "create_display_url", lambda uri: f"/media/{uri[5:]}")
    monkeypatch.setattr(gen_mod.c2pa_service, "read_manifest", lambda _uri: None)
    monkeypatch.setattr(gen_mod, "show_snackbar", lambda _s, _m: iter([None]))
    monkeypatch.setattr(handlers_mod, "show_snackbar", lambda _s, _m: iter([None]))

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

    monkeypatch.setattr(gen_mod, "generate_image_from_prompt_and_images", fake_generate)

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
    import components.gemini_image.generation as gen_mod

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
        gen_mod.me,
        "state",
        lambda cls: svg_state if cls is page_mod.PageState else fake_app_state,
    )
    persisted: list[MediaItem] = []
    monkeypatch.setattr(
        gen_mod,
        "add_media_item_to_firestore",
        lambda item: (setattr(item, "id", f"svg-doc-{len(persisted) + 1}"), persisted.append(item)),
    )
    monkeypatch.setattr(gen_mod, "create_display_url", lambda uri: f"/media/{uri[5:]}")
    monkeypatch.setattr(gen_mod.c2pa_service, "read_manifest", lambda _uri: None)
    snackbars: list[str] = []
    monkeypatch.setattr(
        gen_mod,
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

    monkeypatch.setattr(gen_mod, "generate_image_from_prompt_and_images", fake_svg_generate)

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


def test_nb3_binary_mask_normalization_and_data_url_decoding() -> None:
    """Verify binary mask decoding, strict 0/255 thresholding, NEAREST resize, and alpha fallback."""
    # 1. Grayscale image with anti-aliased edge values (127 -> black, 128/200 -> white)
    raw_img = Image.new("L", (4, 4), color=0)
    raw_img.putpixel((0, 0), 127)
    raw_img.putpixel((1, 0), 128)
    raw_img.putpixel((2, 0), 200)
    buf = io.BytesIO()
    raw_img.save(buf, format="PNG")
    data_url = f"data:image/png;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"

    decoded = gemini_mod.decode_mask_data_url(data_url)
    assert decoded == buf.getvalue()

    norm_bytes, dims, white_px = gemini_mod.normalize_binary_mask_png(
        decoded,
        target_size=(8, 8),
    )
    assert dims == (8, 8)
    assert white_px > 0
    with Image.open(io.BytesIO(norm_bytes)) as out:
        assert out.format == "PNG"
        assert out.mode == "RGB"
        assert out.size == (8, 8)
        raw_rgb = out.tobytes()
        unique_pixels = {
            (raw_rgb[i], raw_rgb[i + 1], raw_rgb[i + 2])
            for i in range(0, len(raw_rgb), 3)
        }
        assert unique_pixels.issubset({(0, 0, 0), (255, 255, 255)})
        assert (255, 255, 255) in unique_pixels
        assert (0, 0, 0) in unique_pixels

    # 2. Alpha-only mask (dark strokes painted on transparent RGBA background)
    alpha_img = Image.new("RGBA", (8, 8), color=(0, 0, 0, 0))
    for x in range(2, 6):
        for y in range(2, 6):
            alpha_img.putpixel((x, y), (10, 10, 10, 255))
    abuf = io.BytesIO()
    alpha_img.save(abuf, format="PNG")
    _, a_dims, a_white = gemini_mod.normalize_binary_mask_png(abuf.getvalue())
    assert a_dims == (8, 8)
    assert a_white == 16

    # 3. All-black mask reports 0 editable pixels
    black_buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(0, 0, 0)).save(black_buf, format="PNG")
    _, _, black_white = gemini_mod.normalize_binary_mask_png(black_buf.getvalue())
    assert black_white == 0

    # 4. Data URL error guards
    with pytest.raises(GenerationError, match="empty"):
        gemini_mod.decode_mask_data_url("")
    with pytest.raises(GenerationError, match="image data URL"):
        gemini_mod.decode_mask_data_url("data:text/plain;base64,aGk=")
    with pytest.raises(GenerationError, match="base64"):
        gemini_mod.decode_mask_data_url("data:image/png;base64,!!!not-b64!!!")

    # 5. Opaque base image flattening (NB3 rejects 4-channel RGBA base images)
    rgb_bytes = _make_png_bytes((16, 12), transparent=False)
    out_rgb, rgb_dims, rgb_flattened = gemini_mod.ensure_opaque_base_image_png(rgb_bytes)
    assert out_rgb == rgb_bytes
    assert rgb_dims == (16, 12)
    assert rgb_flattened is False

    rgba_bytes = _make_png_bytes((16, 12), transparent=True)
    out_flat, flat_dims, flat_flattened = gemini_mod.ensure_opaque_base_image_png(rgba_bytes)
    assert flat_dims == (16, 12)
    assert flat_flattened is True
    with Image.open(io.BytesIO(out_flat)) as flat_img:
        assert flat_img.mode == "RGB"
        assert flat_img.size == (16, 12)
        # Transparent corner (0, 0) composites cleanly onto white (255, 255, 255)
        assert flat_img.getpixel((0, 0)) == (255, 255, 255)
        # Opaque center pixel preserved
        assert flat_img.getpixel((8, 6)) == (255, 200, 0)

    # 6. Oversized base images (> 2048px) are proportionally downscaled for NB3 mask edit
    oversized_bytes = _make_png_bytes((3226, 2914), transparent=False)
    out_scaled, scaled_dims, was_scaled = gemini_mod.ensure_opaque_base_image_png(
        oversized_bytes,
    )
    assert was_scaled is True
    assert scaled_dims == (2048, 1850)
    with Image.open(io.BytesIO(out_scaled)) as scaled_img:
        assert scaled_img.mode == "RGB"
        assert scaled_img.size == (2048, 1850)


def test_nb3_mask_edit_request_builder_and_gaos_wire_serialization() -> None:
    """Verify base_image+mask_image annotations, guards, and google-genai extra_body preservation."""
    nb3_cfg = get_gemini_image_model_config("gemini-nano-banana-3")
    nb21_cfg = get_gemini_image_model_config("gemini-nano-banana-2.1")
    assert nb3_cfg is not None
    assert nb21_cfg is not None
    assert nb21_cfg.supports_mask_edit is False

    req = gemini_mod._build_nb3_interaction_request(
        model_name=nb3_cfg.model_name,
        model_cfg=nb3_cfg,
        prompt="Replace the masked jacket with the denim jacket from the reference photo.",
        images=["gs://b/denim_ref.jpg"],
        aspect_ratio="",
        image_size="2K",
        output_mime_type="image/png",
        base_image="gs://b/portrait.jpg",
        mask_image="gs://b/mask.png",
        thinking_level="MEDIUM",
        include_thoughts=True,
        store_interaction=True,
    )
    assert req["store"] is True
    assert req["response_format"] == [
        {"type": "text"},
        {"type": "image", "mime_type": "image/png", "image_size": "2K"},
    ]
    content = req["input"][0]["content"]
    assert len(content) == 4
    assert content[0] == {
        "type": "image",
        "mime_type": "image/jpeg",
        "uri": "gs://b/portrait.jpg",
        "annotations": [{"type": "image_metadata", "reference_type": "base_image"}],
    }
    assert content[1] == {
        "type": "image",
        "mime_type": "image/png",
        "uri": "gs://b/mask.png",
        "annotations": [{"type": "image_metadata", "reference_type": "mask"}],
    }
    assert content[2] == {
        "type": "image",
        "mime_type": "image/jpeg",
        "uri": "gs://b/denim_ref.jpg",
    }
    assert content[3]["type"] == "text"
    assert req["extra_body"]["input"] == req["input"]

    # NB3 rejects image_size="4K"/"8K" on binary mask edit; builder must omit them
    req_4k = gemini_mod._build_nb3_interaction_request(
        model_name=nb3_cfg.model_name,
        model_cfg=nb3_cfg,
        prompt="Replace the sky",
        images=[],
        aspect_ratio="",
        image_size="4K",
        output_mime_type="image/png",
        base_image="gs://b/portrait.jpg",
        mask_image="gs://b/mask.png",
        store_interaction=True,
    )
    assert req_4k["response_format"] == [
        {"type": "text"},
        {"type": "image", "mime_type": "image/png"},
    ]

    # Validation guards
    with pytest.raises(GenerationError, match="provided together"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="Add sunglasses",
            images=[],
            base_image="gs://b/portrait.jpg",
        )
    with pytest.raises(GenerationError, match="provided together"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="Add sunglasses",
            images=[],
            mask_image="gs://b/mask.png",
        )
    with pytest.raises(GenerationError, match="lossless PNG"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="Add sunglasses",
            images=[],
            base_image="gs://b/portrait.jpg",
            mask_image="gs://b/mask.jpg",
        )
    with pytest.raises(GenerationError, match="prompt"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="   ",
            images=[],
            base_image="gs://b/portrait.jpg",
            mask_image="gs://b/mask.png",
        )
    with pytest.raises(GenerationError, match="cannot be combined"):
        gemini_mod._build_nb3_interaction_request(
            model_name=nb3_cfg.model_name,
            model_cfg=nb3_cfg,
            prompt="Add sunglasses",
            images=[],
            task="upscale",
            base_image="gs://b/portrait.jpg",
            mask_image="gs://b/mask.png",
        )
    with pytest.raises(GenerationError, match="not supported by model"):
        gemini_mod.generate_image_from_prompt_and_images(
            prompt="Add sunglasses",
            images=[],
            aspect_ratio="",
            model_name="gemini-nano-banana-2.1",
            base_image="gs://b/portrait.jpg",
            mask_image="gs://b/mask.png",
        )

    # Regression check against google-genai 2.22.0 ImageContent serializer:
    # Verify extra_body["input"] preserves image_metadata annotations on the wire JSON.
    from google.genai._gaos import models as gaos_models
    from google.genai._gaos import utils as gaos_utils

    body_kwargs = {k: v for k, v in req.items() if k != "extra_body"}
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
        extra_body=req["extra_body"],
    )
    wire = json.loads(serialized.content)
    wire_parts = wire["input"][0]["content"]
    assert wire_parts[0]["annotations"] == [
        {"type": "image_metadata", "reference_type": "base_image"},
    ]
    assert wire_parts[1]["annotations"] == [
        {"type": "image_metadata", "reference_type": "mask"},
    ]


def test_nb3_phase4_mask_edit_ui_events_and_persistence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Mask Edit mode switching, <mask-editor> events, mask upload, and persistence."""
    import pages.gemini_image_generation as page_mod
    from common.metadata import MediaItem
    from components.gemini_image.events import get_on_nb_mode_change

    # 1. Switching to mask_edit resets unsupported 4K/8K image_size to "" and promotes raster upload
    ev_state = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        image_size="4K",
        use_custom_dimensions=True,
        background="transparent",
        uploaded_image_gcs_uris=["gs://bucket/photo.png"],
        uploaded_image_display_urls=["/media/bucket/photo.png"],
        active_interaction_id="v1_old",
        chain_turn_count=1,
        is_chained_followup=True,
    )
    monkeypatch.setattr("components.gemini_image.events.me.state", lambda _cls: ev_state)
    mode_handler = get_on_nb_mode_change(page_mod.PageState)
    mode_handler(SimpleNamespace(value="mask_edit"))
    assert ev_state.nb_mode == "mask_edit"
    assert ev_state.image_size == ""
    assert ev_state.use_custom_dimensions is False
    assert ev_state.background == "auto"
    assert ev_state.mask_base_image_gcs_uri == "gs://bucket/photo.png"
    assert ev_state.mask_base_image_display_url == "/media/bucket/photo.png"
    assert ev_state.uploaded_image_gcs_uris == []
    assert ev_state.active_interaction_id == ""

    # Switching back to generate restores non-empty default image size
    mode_handler(SimpleNamespace(value="generate"))
    assert ev_state.nb_mode == "generate"
    assert ev_state.image_size == "1K"

    # 2. Full /nano-banana Mask Edit flow -> on_mask_change -> _generate_and_save
    import components.gemini_image.generation as gen_mod
    import components.gemini_image.page_handlers as handlers_mod

    mask_state = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="mask_edit",
        image_size="",
        output_mime_type="image/png",
        mask_base_image_gcs_uri="gs://bucket/base.png",
        mask_base_image_display_url="/media/bucket/base.png",
        uploaded_image_gcs_uris=["gs://bucket/extra_ref.png"],
        uploaded_image_display_urls=["/media/bucket/extra_ref.png"],
    )
    fake_app_state = SimpleNamespace(user_email="editor@example.com", theme_mode="light")
    monkeypatch.setattr(
        gen_mod.me,
        "state",
        lambda cls: mask_state if cls is page_mod.PageState else fake_app_state,
    )
    persisted: list[MediaItem] = []
    monkeypatch.setattr(
        gen_mod,
        "add_media_item_to_firestore",
        lambda item: (setattr(item, "id", f"mask-doc-{len(persisted) + 1}"), persisted.append(item)),
    )
    monkeypatch.setattr(gen_mod, "create_display_url", lambda uri: f"/media/{uri[5:]}")
    monkeypatch.setattr(handlers_mod, "create_display_url", lambda uri: f"/media/{uri[5:]}")
    monkeypatch.setattr(gen_mod.c2pa_service, "read_manifest", lambda _uri: None)
    snackbars: list[str] = []
    monkeypatch.setattr(
        gen_mod,
        "show_snackbar",
        lambda _s, msg: (snackbars.append(msg), iter([None]))[1],
    )
    monkeypatch.setattr(
        handlers_mod,
        "show_snackbar",
        lambda _s, msg: (snackbars.append(msg), iter([None]))[1],
    )

    uploaded_masks: list[tuple[str, str, str, bytes]] = []

    def fake_store_to_gcs(
        *,
        folder: str,
        file_name: str,
        mime_type: str,
        contents: bytes,
    ) -> str:
        uploaded_masks.append((folder, file_name, mime_type, contents))
        return f"gs://bucket/{folder}/{file_name}"

    monkeypatch.setattr(gen_mod, "store_to_gcs", fake_store_to_gcs)
    opaque_base_bytes = _make_png_bytes((64, 64), transparent=False)
    rgba_base_bytes = _make_png_bytes((64, 64), transparent=True)
    oversized_base_bytes = _make_png_bytes((3226, 2914), transparent=False)
    monkeypatch.setattr(
        gen_mod,
        "download_from_gcs",
        lambda uri: (
            rgba_base_bytes
            if "rgba" in uri
            else (oversized_base_bytes if "oversized" in uri else opaque_base_bytes)
        ),
    )

    captured_calls: list[dict[str, object]] = []

    def fake_mask_generate(**kwargs: object):
        captured_calls.append(kwargs)
        meta = kwargs["metadata_out"]
        assert isinstance(meta, dict)
        meta["mime_types"] = ["image/png"]
        meta["resolutions"] = ["64x64"]
        meta["thumbnail_uris"] = [None]
        meta["has_alpha"] = [False]
        meta["interaction_id"] = "v1_mask_turn1"
        return ["gs://bucket/gemini_image_generations/masked_out.png"], 2.3, [""], None, [""]

    monkeypatch.setattr(gen_mod, "generate_image_from_prompt_and_images", fake_mask_generate)

    # Without mask strokes, _generate_and_save warns and does not invoke model
    list(page_mod._generate_and_save("Add a red bow", mask_state.uploaded_image_gcs_uris))
    assert captured_calls == []
    assert any("paint a mask" in m.lower() for m in snackbars)

    # Simulate <mask-editor> emitting a binary PNG data URL
    mask_img = Image.new("RGB", (64, 64), color=(0, 0, 0))
    for y in range(16, 48):
        for x in range(16, 48):
            mask_img.putpixel((x, y), (255, 255, 255))
    mbuf = io.BytesIO()
    mask_img.save(mbuf, format="PNG")
    mask_data_url = f"data:image/png;base64,{base64.b64encode(mbuf.getvalue()).decode('ascii')}"

    list(
        page_mod.on_mask_change(
            SimpleNamespace(
                value={
                    "dataUrl": mask_data_url,
                    "width": 64,
                    "height": 64,
                    "hasMask": True,
                    "coveragePct": 25.0,
                },
            ),
        ),
    )
    assert mask_state.mask_has_strokes is True
    assert mask_state.mask_dimensions == "64x64"
    assert mask_state.mask_coverage_pct == 25.0

    # Generate mask edit -> uploads normalized PNG mask once & persists source_images_gcs
    list(page_mod._generate_and_save("Add a red bow", mask_state.uploaded_image_gcs_uris))
    assert len(uploaded_masks) == 1
    assert uploaded_masks[0][0] == "gemini_image_gen_masks"
    assert uploaded_masks[0][2] == "image/png"
    assert len(captured_calls) == 1
    call = captured_calls[0]
    assert call["base_image"] == "gs://bucket/base.png"
    assert str(call["mask_image"]).startswith("gs://bucket/gemini_image_gen_masks/mask_")
    assert call["images"] == ["gs://bucket/extra_ref.png"]
    assert call["aspect_ratio"] == ""
    assert call["store_interaction"] is True
    assert mask_state.show_mask_editor_canvas is False
    assert mask_state.active_interaction_id == "v1_mask_turn1"
    assert len(persisted) == 1
    saved = persisted[0]
    assert saved.mode == "mask_edit"
    assert saved.source_images_gcs == [
        "gs://bucket/base.png",
        call["mask_image"],
        "gs://bucket/extra_ref.png",
    ]

    # Toggle back to mask canvas preserves prior strokes, and Continue resets image_size -> 1K
    list(page_mod.on_toggle_mask_canvas_click(SimpleNamespace()))
    assert mask_state.show_mask_editor_canvas is True
    assert mask_state.mask_has_strokes is True

    list(page_mod.on_continue_click(SimpleNamespace()))
    assert mask_state.nb_mode == "generate"
    assert mask_state.image_size == "1K"
    assert mask_state.is_chained_followup is True
    assert mask_state.active_interaction_id == "v1_mask_turn1"

    # 3. RGBA base image is automatically flattened to an opaque RGB PNG before NB3 call
    mask_state.nb_mode = "mask_edit"
    mask_state.mask_base_image_gcs_uri = "gs://bucket/rgba_sticker.png"
    mask_state.mask_has_strokes = True
    mask_state.mask_data_url = mask_data_url
    uploaded_masks.clear()
    captured_calls.clear()
    list(page_mod._generate_and_save("Add a hair bow", []))
    assert len(uploaded_masks) == 2
    assert uploaded_masks[0][1].startswith("base_opaque_")
    assert uploaded_masks[1][1].startswith("mask_")
    with Image.open(io.BytesIO(uploaded_masks[0][3])) as flat_uploaded:
        assert flat_uploaded.mode == "RGB"
        assert flat_uploaded.size == (64, 64)
    assert str(captured_calls[0]["base_image"]).startswith(
        "gs://bucket/gemini_image_gen_masks/base_opaque_",
    )

    # 3b. Oversized (> 2048px) RGB base image is downscaled proportionally and mask matches exact dims
    mask_state.mask_base_image_gcs_uri = "gs://bucket/oversized_photo.png"
    mask_state.image_size = "4K"
    uploaded_masks.clear()
    captured_calls.clear()
    persisted.clear()
    list(page_mod._generate_and_save("Make this a helicopter", []))
    assert len(uploaded_masks) == 2
    assert uploaded_masks[0][1].startswith("base_opaque_")
    assert uploaded_masks[1][1].startswith("mask_")
    with Image.open(io.BytesIO(uploaded_masks[0][3])) as downscaled_base:
        assert downscaled_base.mode == "RGB"
        assert downscaled_base.size == (2048, 1850)
    with Image.open(io.BytesIO(uploaded_masks[1][3])) as matched_mask:
        assert matched_mask.mode == "RGB"
        assert matched_mask.size == (2048, 1850)
    assert captured_calls[0]["image_size"] is None
    assert persisted[0].original_resolution == "2048x1850"

    # 4. Choose Base library chooser sets base image (not reference media) & has unique keys
    mask_state.uploaded_image_gcs_uris = []
    mask_state.uploaded_image_display_urls = []
    list(
        page_mod.on_mask_base_library_select(
            SimpleNamespace(gcs_uri="gs://bucket/chosen_base.png"),
        ),
    )
    assert mask_state.mask_base_image_gcs_uri == "gs://bucket/chosen_base.png"
    assert mask_state.uploaded_image_gcs_uris == []

    repo_root = Path(__file__).resolve().parent.parent
    chooser_keys: list[str] = []
    for rel_path in (
        Path("pages") / "gemini_image_generation.py",
        Path("components") / "gemini_image" / "input_panel.py",
    ):
        tree = ast.parse((repo_root / rel_path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "library_chooser_button"
            ):
                key_kw = next((kw for kw in node.keywords if kw.arg == "key"), None)
                assert key_kw is not None, f"{rel_path}: library_chooser_button must specify a unique key"
                assert isinstance(key_kw.value, ast.Constant) and isinstance(key_kw.value.value, str)
                assert key_kw.value.value.strip() != ""
                chooser_keys.append(key_kw.value.value)
    assert len(chooser_keys) >= 3
    assert len(chooser_keys) == len(set(chooser_keys)), f"Duplicate chooser keys: {chooser_keys}"


def test_gmcs_38v2_modular_state_helpers_and_page_size() -> None:
    """Verify gmcs-38v.2 extraction: PageState module, helpers, spec resolver, and <500-line page."""
    import components.gemini_image.generation as gen_mod
    import components.gemini_image.state_helpers as helpers_mod
    import pages.gemini_image_generation as page_mod
    from state.gemini_image_generation_state import PageState as ExtractedPageState

    assert page_mod.PageState is ExtractedPageState

    page_path = (
        Path(__file__).resolve().parent.parent / "pages" / "gemini_image_generation.py"
    )
    page_lines = len(page_path.read_text(encoding="utf-8").splitlines())
    assert page_lines < 500, f"Expected pages/gemini_image_generation.py < 500 lines, got {page_lines}"

    # State reset helpers preserve generated_has_alpha when requested (for Chained Session preview)
    s = ExtractedPageState(
        generated_image_urls=["/media/b/img.png"],
        generated_has_alpha=True,
        generated_svg_uri="gs://b/out.svg",
        generated_svg_layer_count=4,
        selected_image_url="/media/b/img.png",
        active_interaction_id="v1_abc",
        chain_turn_count=2,
        is_chained_followup=True,
        chained_preview_url="/media/b/prev.png",
    )
    helpers_mod.clear_generated_outputs(s, clear_has_alpha=False)
    assert s.generated_image_urls == []
    assert s.generated_svg_uri == ""
    assert s.generated_has_alpha is True
    assert s.active_interaction_id == "v1_abc"

    helpers_mod.clear_generated_outputs(s, clear_has_alpha=True)
    helpers_mod.clear_interaction_chain(s)
    assert s.generated_has_alpha is False
    assert s.active_interaction_id == ""
    assert s.chain_turn_count == 0

    # Pure prompt & resolution helpers
    assert helpers_mod.get_appended_prompt("A cat", 0) == "A cat"
    assert helpers_mod.get_appended_prompt("A cat", 3) == "A cat. Give me 3 images."
    assert helpers_mod.get_appended_prompt("A cat!", 2) == "A cat! Give me 2 images."
    assert helpers_mod.get_appended_prompt("", 4) == "Give me 4 images."
    assert helpers_mod.parse_resolution_dims("1024x768") == (1024, 768)
    assert helpers_mod.parse_resolution_dims("invalid") is None

    # Spec resolver guards invalid upscale / custom dimensions cleanly
    up_state = ExtractedPageState(selected_model="gemini-nano-banana-3", nb_mode="upscale")
    spec, err = gen_mod.resolve_generation_spec(up_state, "", [])
    assert spec is None
    assert err and "upscale" in err.lower()

    cust_state = ExtractedPageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="generate",
        use_custom_dimensions=True,
        custom_width="100",
        custom_height="100",
    )
    spec, err = gen_mod.resolve_generation_spec(cust_state, "Hello", [])
    assert spec is None
    assert err and "512" in err


def test_nb3_mode_switch_image_continuity_and_svg_action(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Option A (gmcs-6t6): symmetric source continuity & Actions Layered SVG shortcut."""
    import components.gemini_image.page_handlers as handlers_mod
    import pages.gemini_image_generation as page_mod
    from components.gemini_image.events import get_on_nb_mode_change

    # 1. Symmetric input-slot continuity (no generated output yet)
    s = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="generate",
        uploaded_image_gcs_uris=["gs://bucket/photo.png"],
        uploaded_image_display_urls=["/media/bucket/photo.png"],
    )
    monkeypatch.setattr("components.gemini_image.events.me.state", lambda _cls: s)
    mode_handler = get_on_nb_mode_change(page_mod.PageState)

    # Generate -> Mask Edit moves photo into mask_base
    mode_handler(SimpleNamespace(value="mask_edit"))
    assert s.mask_base_image_gcs_uri == "gs://bucket/photo.png"
    assert s.mask_base_image_display_url == "/media/bucket/photo.png"
    assert s.uploaded_image_gcs_uris == []

    # Mask Edit -> Layered SVG moves mask_base back into uploaded_image_gcs_uris
    mode_handler(SimpleNamespace(value="svg_layering"))
    assert s.mask_base_image_gcs_uri == ""
    assert s.uploaded_image_gcs_uris == ["gs://bucket/photo.png"]
    assert s.uploaded_image_display_urls == ["/media/bucket/photo.png"]

    # 2. Full Generate -> Mask Edit -> Layered SVG generated-output continuity
    s2 = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="generate",
        selected_image_url="/media/bucket/gen_out.png",
        generated_image_urls=["/media/bucket/gen_out.png"],
    )
    monkeypatch.setattr("components.gemini_image.events.me.state", lambda _cls: s2)
    mode_handler(SimpleNamespace(value="mask_edit"))
    assert s2.mask_base_image_gcs_uri == "gs://bucket/gen_out.png"
    assert s2.mask_base_image_display_url == "/media/bucket/gen_out.png"
    assert s2.show_mask_editor_canvas is True

    # Simulate Mask Edit producing a newer result, then switching top toggle -> Layered SVG
    s2.selected_image_url = "/media/bucket/mask_out.png"
    s2.generated_image_urls = ["/media/bucket/mask_out.png"]
    s2.show_mask_editor_canvas = False
    mode_handler(SimpleNamespace(value="svg_layering"))
    assert s2.nb_mode == "svg_layering"
    assert s2.mask_base_image_gcs_uri == ""
    assert s2.uploaded_image_gcs_uris == ["gs://bucket/mask_out.png"]
    assert s2.uploaded_image_display_urls == ["/media/bucket/mask_out.png"]
    assert s2.image_size == "1K"

    # Raw .svg selected_image_url is NEVER promoted into raster inputs
    s3 = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="svg_layering",
        selected_image_url="/media/bucket/vector.svg",
    )
    monkeypatch.setattr("components.gemini_image.events.me.state", lambda _cls: s3)
    mode_handler(SimpleNamespace(value="mask_edit"))
    assert s3.mask_base_image_gcs_uri == ""

    # 3. Actions row Layered SVG shortcut promotes raster output and rejects .svg
    act_state = page_mod.PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="mask_edit",
        image_size="",
        mask_base_image_gcs_uri="gs://bucket/old_base.png",
        selected_image_url="/media/bucket/mask_result.png",
        generated_image_urls=["/media/bucket/mask_result.png"],
        active_interaction_id="v1_mask",
    )
    monkeypatch.setattr(handlers_mod.me, "state", lambda _cls: act_state)
    monkeypatch.setattr(handlers_mod, "create_display_url", lambda uri: f"/media/{uri[5:]}")
    snackbars: list[str] = []
    monkeypatch.setattr(
        handlers_mod,
        "show_snackbar",
        lambda _s, msg: (snackbars.append(msg), iter([None]))[1],
    )
    list(page_mod.on_svg_layering_selected_click(SimpleNamespace()))
    assert act_state.nb_mode == "svg_layering"
    assert act_state.uploaded_image_gcs_uris == ["gs://bucket/mask_result.png"]
    assert act_state.mask_base_image_gcs_uri == ""
    assert act_state.image_size == "1K"
    assert act_state.active_interaction_id == ""
    assert act_state.generated_image_urls == []

    # Guard against raw .svg
    act_state.selected_image_url = "/media/bucket/vector.svg"
    list(page_mod.on_svg_layering_selected_click(SimpleNamespace()))
    assert any("raster" in msg.lower() for msg in snackbars)
