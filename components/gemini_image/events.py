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

"""Shared Mesop event handler factories for Gemini Image Generation pages."""

import mesop as me

from common.utils import create_display_url, https_url_to_gcs_uri
from config.gemini_image_models import (
    NB3_MASK_EDIT_SIZES,
    NB3_SVG_LAYERING_SIZES,
    get_gemini_image_model_config,
)


def get_on_aspect_ratio_change(state_class):
    def on_aspect_ratio_change(e: me.SelectSelectionChangeEvent):
        """Updates the aspect ratio state."""
        me.state(state_class).aspect_ratio = e.value

    return on_aspect_ratio_change


def get_on_image_size_change(state_class):
    def on_image_size_change(e: me.SelectSelectionChangeEvent):
        """Updates the image size state."""
        me.state(state_class).image_size = e.value

    return on_image_size_change


def get_on_use_custom_dimensions_change(state_class):
    def on_use_custom_dimensions_change(e: me.CheckboxChangeEvent):
        """Toggles between preset aspect_ratio/size and custom WIDTHxHEIGHT."""
        me.state(state_class).use_custom_dimensions = e.checked

    return on_use_custom_dimensions_change


def get_on_custom_width_blur(state_class):
    def on_custom_width_blur(e: me.InputBlurEvent):
        """Updates custom width input (512..2048)."""
        me.state(state_class).custom_width = e.value.strip()

    return on_custom_width_blur


def get_on_custom_height_blur(state_class):
    def on_custom_height_blur(e: me.InputBlurEvent):
        """Updates custom height input (512..2048)."""
        me.state(state_class).custom_height = e.value.strip()

    return on_custom_height_blur


def get_on_output_mime_type_change(state_class):
    def on_output_mime_type_change(e: me.SelectSelectionChangeEvent):
        """Updates the requested output MIME type (image/png or image/jpeg)."""
        state = me.state(state_class)
        if getattr(state, "background", "auto") == "transparent":
            state.output_mime_type = "image/png"
            return
        state.output_mime_type = e.value

    return on_output_mime_type_change


def get_on_background_change(state_class):
    def on_background_change(e: me.SelectSelectionChangeEvent):
        """Updates background mode (auto/opaque/transparent), locking PNG for transparent."""
        state = me.state(state_class)
        state.background = e.value
        if e.value == "transparent" and hasattr(state, "output_mime_type"):
            state.output_mime_type = "image/png"

    return on_background_change


def get_on_preview_backdrop_change(state_class):
    def on_preview_backdrop_change(e: me.ButtonToggleChangeEvent):
        """Updates the preview backdrop (checkerboard/light/dark) for transparent images."""
        if e.value:
            me.state(state_class).preview_backdrop = e.value

    return on_preview_backdrop_change


def _is_raster_image_uri(uri: str) -> bool:
    """Return True when a URI looks like a non-SVG raster image."""
    clean = (uri or "").split("?", 1)[0].strip().lower()
    return clean.endswith((".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif"))


def _reset_mask_canvas_fields(state) -> None:
    """Clear mask stroke fields and bump the canvas reset token when present."""
    if hasattr(state, "mask_data_url"):
        state.mask_data_url = ""
        state.mask_dimensions = ""
        state.mask_has_strokes = False
        state.mask_coverage_pct = 0.0
    if hasattr(state, "mask_reset_token"):
        state.mask_reset_token += 1


def _selected_raster_output(state) -> tuple[str, str]:
    """Return ``(gcs_uri, display_url)`` for a selected raster output, or ``("", "")``."""
    selected_url = getattr(state, "selected_image_url", "") or ""
    if not selected_url or not _is_raster_image_uri(selected_url):
        return "", ""
    gcs_uri = https_url_to_gcs_uri(selected_url)
    if not gcs_uri or not _is_raster_image_uri(gcs_uri):
        return "", ""
    return gcs_uri, selected_url


def _chained_raster_image(state) -> tuple[str, str]:
    """Return ``(gcs_uri, display_url)`` for a chained preview image, or ``("", "")``."""
    chained_url = getattr(state, "chained_preview_url", "") or ""
    if not chained_url or not _is_raster_image_uri(chained_url):
        return "", ""
    gcs_uri = (
        chained_url
        if chained_url.startswith("gs://")
        else https_url_to_gcs_uri(chained_url)
    )
    if not gcs_uri or not _is_raster_image_uri(gcs_uri):
        return "", ""
    return gcs_uri, chained_url


def _set_first_uploaded_image(
    state,
    gcs_uri: str,
    display_url: str,
    *,
    replace: bool,
) -> None:
    """Place ``gcs_uri`` at index 0 of ``uploaded_image_gcs_uris`` (or replace the list)."""
    if not hasattr(state, "uploaded_image_gcs_uris"):
        return
    display = display_url or create_display_url(gcs_uri)
    if replace:
        state.uploaded_image_gcs_uris = [gcs_uri]
        if hasattr(state, "uploaded_image_display_urls"):
            state.uploaded_image_display_urls = [display]
        return

    uris = list(state.uploaded_image_gcs_uris)
    displays = (
        list(state.uploaded_image_display_urls)
        if hasattr(state, "uploaded_image_display_urls")
        else []
    )
    if gcs_uri in uris:
        idx = uris.index(gcs_uri)
        uris.pop(idx)
        if idx < len(displays):
            displays.pop(idx)
    uris.insert(0, gcs_uri)
    state.uploaded_image_gcs_uris = uris
    if hasattr(state, "uploaded_image_display_urls"):
        displays.insert(0, display)
        state.uploaded_image_display_urls = displays


def transition_nb_state(
    state,
    *,
    next_mode: str,
    prev_mode: str | None = None,
    source_image_uri: str | None = None,
    clear_chain: bool = False,
) -> None:
    """Centralize mode, model, and deep-link transitions for Nano Banana 3.

    Determines the single active working image (explicit source > visible mask
    base > selected generated output > chained preview > mask base > first
    uploaded input), places it in the target mode's primary slot, and clears
    stale state from the previous mode.
    """
    prev = prev_mode if prev_mode is not None else getattr(state, "nb_mode", "generate")
    mask_base_gcs = getattr(state, "mask_base_image_gcs_uri", "") or ""
    mask_base_display = getattr(state, "mask_base_image_display_url", "") or ""
    selected_gcs, selected_display = _selected_raster_output(state)
    chained_gcs, chained_display = _chained_raster_image(state)
    show_canvas = getattr(state, "show_mask_editor_canvas", True)

    active_gcs = ""
    active_display = ""
    from_uploaded_first = False
    replace_inputs = False

    if source_image_uri:
        src_gcs = (
            source_image_uri
            if source_image_uri.startswith("gs://")
            else https_url_to_gcs_uri(source_image_uri.split("?", 1)[0])
        )
        if src_gcs and _is_raster_image_uri(src_gcs):
            active_gcs = src_gcs
            active_display = create_display_url(src_gcs)
    elif (
        prev == "mask_edit"
        and show_canvas
        and mask_base_gcs
        and _is_raster_image_uri(mask_base_gcs)
    ):
        active_gcs = mask_base_gcs
        active_display = mask_base_display
        replace_inputs = next_mode == "upscale"
    elif selected_gcs:
        active_gcs = selected_gcs
        active_display = selected_display
        replace_inputs = True
    elif chained_gcs:
        active_gcs = chained_gcs
        active_display = chained_display
        replace_inputs = True
    elif mask_base_gcs and _is_raster_image_uri(mask_base_gcs):
        active_gcs = mask_base_gcs
        active_display = mask_base_display
        replace_inputs = next_mode == "upscale"
    elif getattr(state, "uploaded_image_gcs_uris", None):
        first_uri = state.uploaded_image_gcs_uris[0]
        if _is_raster_image_uri(first_uri):
            active_gcs = first_uri
            displays = getattr(state, "uploaded_image_display_urls", None) or []
            active_display = displays[0] if displays else create_display_url(first_uri)
            from_uploaded_first = True

    if hasattr(state, "nb_mode"):
        state.nb_mode = next_mode

    if next_mode == "mask_edit":
        if (
            hasattr(state, "mask_base_image_gcs_uri")
            and active_gcs
            and _is_raster_image_uri(active_gcs)
        ):
            if from_uploaded_first and getattr(state, "uploaded_image_gcs_uris", None):
                state.uploaded_image_gcs_uris.pop(0)
                if getattr(state, "uploaded_image_display_urls", None):
                    state.uploaded_image_display_urls.pop(0)
            state.mask_base_image_gcs_uri = active_gcs
            if hasattr(state, "mask_base_image_display_url"):
                state.mask_base_image_display_url = (
                    active_display or create_display_url(active_gcs)
                )
            _reset_mask_canvas_fields(state)
    else:
        if prev == "mask_edit" and hasattr(state, "mask_base_image_gcs_uri"):
            state.mask_base_image_gcs_uri = ""
            if hasattr(state, "mask_base_image_display_url"):
                state.mask_base_image_display_url = ""
            _reset_mask_canvas_fields(state)

        if active_gcs:
            if next_mode == "upscale":
                _set_first_uploaded_image(
                    state, active_gcs, active_display, replace=True
                )
            elif source_image_uri or replace_inputs or prev == "mask_edit":
                _set_first_uploaded_image(
                    state,
                    active_gcs,
                    active_display,
                    replace=replace_inputs and not source_image_uri,
                )

    model_cfg = get_gemini_image_model_config(state.selected_model)
    if next_mode == "upscale":
        allowed = (
            model_cfg.supported_upscale_sizes
            if model_cfg and model_cfg.supported_upscale_sizes
            else ["2K", "4K", "8K"]
        )
        if state.image_size not in allowed:
            state.image_size = "4K" if "4K" in allowed else allowed[0]
        if hasattr(state, "use_custom_dimensions"):
            state.use_custom_dimensions = False
        _clear_interaction_chain(state)
    elif next_mode == "svg_layering":
        if state.image_size not in NB3_SVG_LAYERING_SIZES:
            state.image_size = NB3_SVG_LAYERING_SIZES[0]
        if hasattr(state, "use_custom_dimensions"):
            state.use_custom_dimensions = False
        if hasattr(state, "background"):
            state.background = "auto"
        if (
            hasattr(state, "thinking_level")
            and model_cfg
            and model_cfg.supported_thinking_levels
            and state.thinking_level not in model_cfg.supported_thinking_levels
        ):
            state.thinking_level = "HIGH"
        _clear_interaction_chain(state)
    elif next_mode == "mask_edit":
        if state.image_size not in NB3_MASK_EDIT_SIZES:
            state.image_size = ""
        if hasattr(state, "use_custom_dimensions"):
            state.use_custom_dimensions = False
        if hasattr(state, "background"):
            state.background = "auto"
        if hasattr(state, "show_mask_editor_canvas"):
            state.show_mask_editor_canvas = True
        _clear_interaction_chain(state)
    elif next_mode == "generate":
        if not state.image_size:
            state.image_size = (
                model_cfg.supported_image_sizes[0]
                if model_cfg and model_cfg.supported_image_sizes
                else "1K"
            )
        if clear_chain:
            _clear_interaction_chain(state)

    if (next_mode != "generate" or source_image_uri) and hasattr(
        state,
        "suggested_transformations",
    ):
        state.suggested_transformations = []


def _carry_image_across_mode_switch(state, prev_mode: str, next_mode: str) -> None:
    """Preserve the active working raster image symmetrically across NB3 modes."""
    transition_nb_state(state, next_mode=next_mode, prev_mode=prev_mode)


def get_on_nb_mode_change(state_class):
    def on_nb_mode_change(e: me.ButtonToggleChangeEvent):
        """Switches Nano Banana 3 between Generate, Upscale, Layered SVG, and Mask Edit modes."""
        if not e.value:
            return
        state = me.state(state_class)
        prev_mode = getattr(state, "nb_mode", "generate")
        if e.value == prev_mode:
            return
        transition_nb_state(state, next_mode=e.value, prev_mode=prev_mode)

    return on_nb_mode_change


def _clear_interaction_chain(state) -> None:
    """Reset stateful Interactions API multi-turn session fields when present."""
    if hasattr(state, "active_interaction_id"):
        state.active_interaction_id = ""
    if hasattr(state, "chain_turn_count"):
        state.chain_turn_count = 0
    if hasattr(state, "is_chained_followup"):
        state.is_chained_followup = False
    if hasattr(state, "chained_preview_url"):
        state.chained_preview_url = ""


def get_on_num_images_change(state_class):
    def on_num_images_change(e: me.SelectSelectionChangeEvent):
        """Updates the num_images_to_generate state."""
        me.state(state_class).num_images_to_generate = int(e.value)

    return on_num_images_change


def get_on_search_change(state_class):
    def on_search_change(e: me.CheckboxChangeEvent):
        """Updates the use_search state."""
        me.state(state_class).use_search = e.checked

    return on_search_change


def get_on_image_search_change(state_class):
    def on_image_search_change(e: me.CheckboxChangeEvent):
        """Updates the use_image_search state."""
        me.state(state_class).use_image_search = e.checked

    return on_image_search_change


def get_on_include_thoughts_change(state_class):
    def on_include_thoughts_change(e: me.CheckboxChangeEvent):
        """Updates the include_thoughts state."""
        me.state(state_class).include_thoughts = e.checked

    return on_include_thoughts_change


def get_on_thinking_level_change(state_class):
    def on_thinking_level_change(e: me.SelectSelectionChangeEvent):
        """Updates the thinking_level state."""
        me.state(state_class).thinking_level = e.value

    return on_thinking_level_change


def get_on_model_select(state_class):
    def on_model_select(e: me.WebEvent):
        """Updates the selected model and clamps out-of-range options."""
        state = me.state(state_class)

        val = e.value
        if isinstance(val, dict):
            val = val.get("value") or val.get("modelName")

        if not val:
            val = e.key

        if not val:
            return

        if state.selected_model != val:
            chained_gcs, chained_display = _chained_raster_image(state)
            if chained_gcs:
                _set_first_uploaded_image(
                    state,
                    chained_gcs,
                    chained_display,
                    replace=True,
                )
            _clear_interaction_chain(state)

        state.selected_model = val
        model_cfg = get_gemini_image_model_config(val)
        if model_cfg is None:
            state.image_size = "1K"
            state.aspect_ratio = "1:1"
            if hasattr(state, "background"):
                state.background = "auto"
            if hasattr(state, "nb_mode"):
                transition_nb_state(state, next_mode="generate", clear_chain=True)
            return

        if state.aspect_ratio not in model_cfg.supported_aspect_ratios:
            state.aspect_ratio = "1:1"

        if (
            model_cfg.supported_image_sizes
            and state.image_size not in model_cfg.supported_image_sizes
        ):
            state.image_size = model_cfg.supported_image_sizes[0]

        if (
            hasattr(state, "use_custom_dimensions")
            and not model_cfg.supports_custom_dimensions
        ):
            state.use_custom_dimensions = False

        if hasattr(state, "background"):
            if (
                not model_cfg.supported_backgrounds
                or state.background not in model_cfg.supported_backgrounds
            ):
                state.background = "auto"

        if hasattr(state, "nb_mode"):
            if not model_cfg.supports_interactions or (
                state.nb_mode == "mask_edit" and not model_cfg.supports_mask_edit
            ):
                transition_nb_state(state, next_mode="generate", clear_chain=True)
                if not state.image_size and model_cfg.supported_image_sizes:
                    state.image_size = model_cfg.supported_image_sizes[0]

        if (
            hasattr(state, "thinking_level")
            and model_cfg.supports_thinking
            and model_cfg.supported_thinking_levels
            and state.thinking_level not in model_cfg.supported_thinking_levels
        ):
            state.thinking_level = model_cfg.supported_thinking_levels[-1]

    return on_model_select


def get_on_prompt_blur(state_class):
    def on_prompt_blur(e: me.InputBlurEvent):
        """Updates the prompt state when the input loses focus."""
        me.state(state_class).prompt = e.value

    return on_prompt_blur


def get_on_remove_image(state_class):
    def on_remove_image(e: me.ClickEvent):
        """Removes an uploaded image from the state."""
        state = me.state(state_class)
        index = int(e.key)
        if 0 <= index < len(state.uploaded_image_gcs_uris):
            state.uploaded_image_gcs_uris.pop(index)
            state.uploaded_image_display_urls.pop(index)
            if hasattr(state, "image_descriptions") and 0 <= index < len(
                state.image_descriptions,
            ):
                state.image_descriptions.pop(index)

    return on_remove_image


def get_on_thumbnail_click(state_class):
    def on_thumbnail_click(e: me.ClickEvent):
        """Updates the selected image URL when a thumbnail is clicked."""
        me.state(state_class).selected_image_url = e.key

    return on_thumbnail_click
