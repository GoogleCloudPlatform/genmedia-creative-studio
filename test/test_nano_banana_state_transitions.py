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

"""Unit tests for Nano Banana 3 mode transitions, deep links, and Continue state."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("PROJECT_ID", "test-project")
os.environ.setdefault("LOCATION", "us-central1")
os.environ.setdefault("VEO_PROJECT_ID", "test-project")
os.environ.setdefault("VEO_LOCATION", "us-central1")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import components.gemini_image.events as events_mod
import components.gemini_image.page_handlers as handlers_mod
from components.gemini_image.events import get_on_model_select, get_on_nb_mode_change
from state.gemini_image_generation_state import PageState


def _fake_display_url(uri: str) -> str:
    return f"/media/{uri[5:]}" if uri.startswith("gs://") else uri


def test_continue_with_multiple_results_uses_selected_image_statelessly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Case 1: Continue with >1 generated images must pass the selected image explicitly."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="generate",
        active_interaction_id="v1_multi",
        generated_image_urls=[
            "/media/bucket/first.png",
            "/media/bucket/second.png",
        ],
        selected_image_url="/media/bucket/second.png",
    )
    monkeypatch.setattr(handlers_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(handlers_mod, "create_display_url", _fake_display_url)

    list(handlers_mod.on_continue_click(SimpleNamespace()))

    assert state.nb_mode == "generate"
    assert state.is_chained_followup is False
    assert state.active_interaction_id == ""
    assert state.chained_preview_url == ""
    assert state.uploaded_image_gcs_uris == ["gs://bucket/second.png"]
    assert state.uploaded_image_display_urls == ["/media/bucket/second.png"]


def test_library_edit_deep_link_resets_upscale_mode_to_generate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Case 2: Library Edit link without ?mode resets Upscale back to Generate."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="upscale",
        image_size="4K",
        uploaded_image_gcs_uris=["gs://bucket/old.png"],
        uploaded_image_display_urls=["/media/bucket/old.png"],
    )
    monkeypatch.setattr(handlers_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(
        handlers_mod.me,
        "query_params",
        {"image_uri": "gs://bucket/library_edit.png"},
    )
    monkeypatch.setattr(handlers_mod, "create_display_url", _fake_display_url)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    list(handlers_mod.on_load(SimpleNamespace()))

    assert state.nb_mode == "generate"
    assert state.uploaded_image_gcs_uris[0] == "gs://bucket/library_edit.png"
    assert state.uploaded_image_display_urls[0] == "/media/bucket/library_edit.png"


def test_upscale_deep_link_replaces_existing_loaded_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Case 3: Upscale link puts its image first (as the sole upscale input)."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="generate",
        uploaded_image_gcs_uris=["gs://bucket/first.png"],
        uploaded_image_display_urls=["/media/bucket/first.png"],
    )
    monkeypatch.setattr(handlers_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(
        handlers_mod.me,
        "query_params",
        {"mode": "upscale", "image_uri": "gs://bucket/target.png"},
    )
    monkeypatch.setattr(handlers_mod, "create_display_url", _fake_display_url)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    list(handlers_mod.on_load(SimpleNamespace()))

    assert state.nb_mode == "upscale"
    assert state.uploaded_image_gcs_uris == ["gs://bucket/target.png"]
    assert state.uploaded_image_display_urls == ["/media/bucket/target.png"]


def test_continue_then_switch_mode_preserves_chained_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Case 4a: Switching mode after Continue carries chained_preview_url into inputs."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="generate",
        active_interaction_id="v1_chain",
        is_chained_followup=True,
        chained_preview_url="/media/bucket/chained.png",
        uploaded_image_gcs_uris=[],
        uploaded_image_display_urls=[],
    )
    monkeypatch.setattr(events_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    get_on_nb_mode_change(PageState)(SimpleNamespace(value="svg_layering"))

    assert state.nb_mode == "svg_layering"
    assert state.is_chained_followup is False
    assert state.chained_preview_url == ""
    assert state.uploaded_image_gcs_uris == ["gs://bucket/chained.png"]
    assert state.uploaded_image_display_urls == ["/media/bucket/chained.png"]


def test_continue_then_switch_model_preserves_chained_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Case 4b: Switching to an older model after Continue preserves the working image."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="generate",
        active_interaction_id="v1_chain",
        is_chained_followup=True,
        chained_preview_url="/media/bucket/chained.png",
        uploaded_image_gcs_uris=[],
        uploaded_image_display_urls=[],
    )
    monkeypatch.setattr(events_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    get_on_model_select(PageState)(SimpleNamespace(value="gemini-3-pro-image", key=""))

    assert state.selected_model == "gemini-3-pro-image"
    assert state.is_chained_followup is False
    assert state.chained_preview_url == ""
    assert state.uploaded_image_gcs_uris == ["gs://bucket/chained.png"]
    assert state.uploaded_image_display_urls == ["/media/bucket/chained.png"]


def test_mask_edit_visible_base_wins_over_stale_selected_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rarer 1: Visible mask base B wins over stale selected_image_url A on mode switch."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="mask_edit",
        selected_image_url="/media/bucket/gen_a.png",
        generated_image_urls=["/media/bucket/gen_a.png"],
        mask_base_image_gcs_uri="gs://bucket/base_b.png",
        mask_base_image_display_url="/media/bucket/base_b.png",
        show_mask_editor_canvas=True,
    )
    monkeypatch.setattr(events_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    get_on_nb_mode_change(PageState)(SimpleNamespace(value="upscale"))

    assert state.nb_mode == "upscale"
    assert state.uploaded_image_gcs_uris == ["gs://bucket/base_b.png"]
    assert state.mask_base_image_gcs_uri == ""


def test_mask_edit_switch_to_model_without_mask_support_moves_base_to_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rarer 2: Switching from Mask Edit to a model without mask support moves base to inputs."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="mask_edit",
        mask_base_image_gcs_uri="gs://bucket/base_b.png",
        mask_base_image_display_url="/media/bucket/base_b.png",
        mask_has_strokes=True,
        mask_data_url="data:image/png;base64,abc",
        uploaded_image_gcs_uris=[],
        uploaded_image_display_urls=[],
    )
    monkeypatch.setattr(events_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    get_on_model_select(PageState)(SimpleNamespace(value="gemini-3-pro-image", key=""))

    assert state.nb_mode == "generate"
    assert state.uploaded_image_gcs_uris == ["gs://bucket/base_b.png"]
    assert state.mask_base_image_gcs_uri == ""
    assert state.mask_has_strokes is False


def test_continue_after_mask_edit_clears_old_mask_base_and_strokes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rarer 3: Continue after a mask edit clears old mask base and strokes."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="mask_edit",
        active_interaction_id="v1_mask",
        mask_base_image_gcs_uri="gs://bucket/old_base.png",
        mask_base_image_display_url="/media/bucket/old_base.png",
        mask_has_strokes=True,
        mask_data_url="data:image/png;base64,abc",
        generated_image_urls=["/media/bucket/mask_result.png"],
        selected_image_url="/media/bucket/mask_result.png",
    )
    monkeypatch.setattr(handlers_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(handlers_mod, "create_display_url", _fake_display_url)

    list(handlers_mod.on_continue_click(SimpleNamespace()))

    assert state.nb_mode == "generate"
    assert state.mask_base_image_gcs_uri == ""
    assert state.mask_base_image_display_url == ""
    assert state.mask_has_strokes is False
    assert state.mask_data_url == ""


def test_upscale_deep_link_upgrades_model_when_current_lacks_upscale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rarer 4: Upscale link switches to an interactions-capable model if current lacks it."""
    state = PageState(
        selected_model="gemini-3-pro-image",
        nb_mode="generate",
    )
    monkeypatch.setattr(handlers_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(
        handlers_mod.me,
        "query_params",
        {"mode": "upscale", "image_uri": "gs://bucket/img.png"},
    )
    monkeypatch.setattr(handlers_mod, "create_display_url", _fake_display_url)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    list(handlers_mod.on_load(SimpleNamespace()))

    assert state.nb_mode == "upscale"
    assert state.selected_model == "gemini-nano-banana-3"
    assert state.uploaded_image_gcs_uris == ["gs://bucket/img.png"]


def test_suggested_transformations_hidden_in_upscale_mode() -> None:
    """Rarer 5: actions_panel must not render suggested_transformations in Upscale mode."""
    panel_src = Path("components/gemini_image/actions_panel.py").read_text(
        encoding="utf-8",
    )
    # Locate the rendering block for state.suggested_transformations
    idx = panel_src.index("for transformation in state.suggested_transformations:")
    guard_snippet = panel_src[max(0, idx - 700) : idx]
    assert "not is_upscale_mode" in guard_snippet
    assert "and state.suggested_transformations" in guard_snippet


def test_same_mode_toggle_is_noop_in_mask_edit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Re-emitting the active mask_edit mode must not clear painted strokes."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="mask_edit",
        mask_base_image_gcs_uri="gs://bucket/base.png",
        mask_base_image_display_url="/media/bucket/base.png",
        mask_has_strokes=True,
        mask_data_url="data:image/png;base64,abc",
        mask_reset_token=3,
    )
    monkeypatch.setattr(events_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    get_on_nb_mode_change(PageState)(SimpleNamespace(value="mask_edit"))

    assert state.nb_mode == "mask_edit"
    assert state.mask_has_strokes is True
    assert state.mask_data_url == "data:image/png;base64,abc"
    assert state.mask_reset_token == 3


@pytest.mark.parametrize("target_mode", ["generate", "upscale"])
def test_svg_deep_link_ignored_for_raster_modes(
    monkeypatch: pytest.MonkeyPatch,
    target_mode: str,
) -> None:
    """Deep links with .svg URIs must not be placed into raster-only mode inputs."""
    state = PageState(
        selected_model="gemini-nano-banana-3",
        nb_mode="generate",
        uploaded_image_gcs_uris=[],
        uploaded_image_display_urls=[],
    )
    monkeypatch.setattr(handlers_mod.me, "state", lambda _cls: state)
    monkeypatch.setattr(
        handlers_mod.me,
        "query_params",
        {"mode": target_mode, "image_uri": "gs://bucket/vector.svg"},
    )
    monkeypatch.setattr(handlers_mod, "create_display_url", _fake_display_url)
    monkeypatch.setattr(events_mod, "create_display_url", _fake_display_url)

    list(handlers_mod.on_load(SimpleNamespace()))

    assert state.nb_mode == target_mode
    assert state.uploaded_image_gcs_uris == []
    assert state.uploaded_image_display_urls == []
