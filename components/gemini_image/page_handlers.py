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

"""Page-level Mesop event handlers for the Gemini Image Generation (/nano-banana) workspace."""

import json

import mesop as me

from common.analytics import analytics_logger, log_ui_click
from common.storage import store_to_gcs
from common.utils import create_display_url, https_url_to_gcs_uri
from components.gemini_image.events import transition_nb_state
from components.gemini_image.generation import generate_and_save
from components.gemini_image.state_helpers import (
    clear_generated_outputs,
    clear_interaction_chain,
    get_all_image_presets,
    reset_mask_strokes,
    show_snackbar,
)
from components.library.events import LibrarySelectionChangeEvent
from config.gemini_image_models import (
    DEFAULT_GEMINI_IMAGE_MODEL_NAME,
    GEMINI_IMAGE_MODELS,
    NB3_MASK_EDIT_SIZES,
    NB3_SVG_LAYERING_SIZES,
    get_gemini_image_model_config,
)
from models.gemini import generate_transformation_prompts
from state.gemini_image_generation_state import PageState
from state.state import AppState


def _max_input_images_for_state(state: PageState) -> int:
    """Return the maximum reference asset count allowed for the active model/mode."""
    model_config = get_gemini_image_model_config(state.selected_model)
    is_upscale = bool(
        model_config
        and model_config.supports_interactions
        and state.nb_mode == "upscale",
    )
    if is_upscale:
        return 1
    return model_config.max_input_images if model_config else 3


def on_upload(e: me.UploadEvent):
    """Store uploaded reference files in GCS and append them to page state."""
    state = me.state(PageState)
    max_input_images = _max_input_images_for_state(state)

    upload_slots_available = max_input_images - len(state.uploaded_image_gcs_uris)
    files_to_upload = e.files[:upload_slots_available]

    if not files_to_upload:
        yield from show_snackbar(
            state,
            f"You can upload a maximum of {max_input_images} images.",
        )
        return

    if len(e.files) > len(files_to_upload):
        yield from show_snackbar(
            state,
            f"You can upload a maximum of {max_input_images} images. "
            "Some files were not uploaded.",
        )

    for file in files_to_upload:
        gcs_url = store_to_gcs(
            "gemini_image_gen_references",
            file.name,
            file.mime_type,
            file.getvalue(),
        )
        state.uploaded_image_gcs_uris.append(gcs_url)
        state.uploaded_image_display_urls.append(create_display_url(gcs_url))
    yield


def on_library_select(e: LibrarySelectionChangeEvent):
    """Append a selected library image's GCS URI to reference uploads."""
    state = me.state(PageState)
    max_input_images = _max_input_images_for_state(state)

    if len(state.uploaded_image_gcs_uris) >= max_input_images:
        yield from show_snackbar(
            state,
            f"You can upload a maximum of {max_input_images} images.",
        )
        return

    state.uploaded_image_gcs_uris.append(e.gcs_uri)
    state.uploaded_image_display_urls.append(create_display_url(e.gcs_uri))
    yield


def on_remove_image(e: me.ClickEvent):
    """Remove a reference image by index."""
    state = me.state(PageState)
    del state.uploaded_image_gcs_uris[int(e.key)]
    del state.uploaded_image_display_urls[int(e.key)]
    yield


def on_mask_base_upload(e: me.UploadEvent):
    """Upload a raster base image for interactive binary mask editing."""
    state = me.state(PageState)
    if not e.files:
        return
    file = e.files[0]
    if file.name.lower().endswith(".svg") or file.mime_type == "image/svg+xml":
        yield from show_snackbar(
            state,
            "Mask editing requires a raster base image (PNG, JPEG, or WebP).",
        )
        return
    gcs_url = store_to_gcs(
        "gemini_image_gen_references",
        file.name,
        file.mime_type,
        file.getvalue(),
    )
    state.mask_base_image_gcs_uri = gcs_url
    state.mask_base_image_display_url = create_display_url(gcs_url)
    reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    yield


def on_mask_base_library_select(e: LibrarySelectionChangeEvent):
    """Select an existing Library raster image as the mask edit base image."""
    state = me.state(PageState)
    if not e.gcs_uri or e.gcs_uri.split("?", 1)[0].lower().endswith(".svg"):
        yield from show_snackbar(
            state,
            "Mask editing requires a raster base image (PNG, JPEG, or WebP).",
        )
        return
    state.mask_base_image_gcs_uri = e.gcs_uri
    state.mask_base_image_display_url = create_display_url(e.gcs_uri)
    reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    yield


def on_remove_mask_base(e: me.ClickEvent):
    """Remove the loaded mask base image and clear the mask canvas."""
    state = me.state(PageState)
    state.mask_base_image_gcs_uri = ""
    state.mask_base_image_display_url = ""
    reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    yield


def on_mask_change(e: me.WebEvent):
    """Receive exported strict binary PNG mask data from <mask-editor>."""
    state = me.state(PageState)
    payload = e.value if isinstance(e.value, dict) else {}
    has_mask = bool(payload.get("hasMask"))
    data_url = str(payload.get("dataUrl") or "") if has_mask else ""
    width = int(payload.get("width") or 0)
    height = int(payload.get("height") or 0)
    coverage = float(payload.get("coveragePct") or 0.0)
    state.mask_has_strokes = has_mask and bool(data_url)
    state.mask_data_url = data_url
    state.mask_dimensions = f"{width}x{height}" if width > 0 and height > 0 else ""
    state.mask_coverage_pct = coverage if state.mask_has_strokes else 0.0
    yield


def on_toggle_mask_canvas_click(e: me.ClickEvent):
    """Return to the interactive mask editor canvas with prior strokes intact."""
    state = me.state(PageState)
    state.show_mask_editor_canvas = True
    yield


def on_view_mask_result_click(e: me.ClickEvent):
    """Switch the right column back to the latest mask-edited image result."""
    state = me.state(PageState)
    if state.generated_image_urls:
        state.show_mask_editor_canvas = False
    yield


def on_mask_edit_selected_click(e: me.ClickEvent):
    """Promote the selected generated raster image into NB3 Mask Edit mode."""
    state = me.state(PageState)
    if not state.selected_image_url:
        yield from show_snackbar(state, "Please select an image to mask-edit.")
        return
    if state.selected_image_url.split("?", 1)[0].lower().endswith(".svg"):
        yield from show_snackbar(
            state,
            "Mask editing requires a raster image (PNG or JPEG).",
        )
        return
    gcs_uri = https_url_to_gcs_uri(state.selected_image_url)
    state.nb_mode = "mask_edit"
    state.use_custom_dimensions = False
    state.background = "auto"
    if state.image_size not in NB3_MASK_EDIT_SIZES:
        state.image_size = ""
    state.mask_base_image_gcs_uri = gcs_uri
    state.mask_base_image_display_url = create_display_url(gcs_uri)
    reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    clear_generated_outputs(state)
    clear_interaction_chain(state)
    yield


def on_clear_click(e: me.ClickEvent):
    """Reset the page state to initial values, clearing all inputs and outputs."""
    state = me.state(PageState)
    clear_generated_outputs(state)
    clear_interaction_chain(state)
    state.mask_base_image_gcs_uri = ""
    state.mask_base_image_display_url = ""
    reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    state.prompt = ""
    state.uploaded_image_gcs_uris = []
    state.uploaded_image_display_urls = []
    state.previous_media_item_id = None
    state.num_images_to_generate = 0
    state.suggested_transformations = []
    yield


def on_unchain_click(e: me.ClickEvent):
    """Break the active stateful Interactions API session without clearing inputs."""
    state = me.state(PageState)
    clear_interaction_chain(state)
    yield


def on_upscale_selected_click(e: me.ClickEvent):
    """Promote the selected generated image into native NB3 Upscale mode."""
    state = me.state(PageState)
    if not state.selected_image_url:
        yield from show_snackbar(state, "Please select an image to upscale.")
        return
    if state.selected_image_url.split("?", 1)[0].lower().endswith(".svg"):
        yield from show_snackbar(
            state,
            "Upscaling requires a raster image (PNG, JPEG, or WebP).",
        )
        return

    gcs_uri = https_url_to_gcs_uri(state.selected_image_url)
    model_cfg = get_gemini_image_model_config(state.selected_model)
    allowed_sizes = (
        model_cfg.supported_upscale_sizes
        if model_cfg and model_cfg.supported_upscale_sizes
        else ["2K", "4K", "8K"]
    )
    state.nb_mode = "upscale"
    state.use_custom_dimensions = False
    if state.image_size not in allowed_sizes:
        state.image_size = "4K" if "4K" in allowed_sizes else allowed_sizes[0]
    state.uploaded_image_gcs_uris = [gcs_uri]
    state.uploaded_image_display_urls = [create_display_url(gcs_uri)]
    state.mask_base_image_gcs_uri = ""
    state.mask_base_image_display_url = ""
    reset_mask_strokes(state)
    clear_generated_outputs(state)
    clear_interaction_chain(state)
    yield


def on_svg_layering_selected_click(e: me.ClickEvent):
    """Promote the selected generated raster image into NB3 Layered SVG mode."""
    state = me.state(PageState)
    if not state.selected_image_url:
        yield from show_snackbar(state, "Please select an image for Layered SVG.")
        return
    if state.selected_image_url.split("?", 1)[0].lower().endswith(".svg"):
        yield from show_snackbar(
            state,
            "Layered SVG conditioning requires a raster image (PNG, JPEG, or WebP).",
        )
        return

    gcs_uri = https_url_to_gcs_uri(state.selected_image_url)
    state.nb_mode = "svg_layering"
    state.use_custom_dimensions = False
    state.background = "auto"
    if state.image_size not in NB3_SVG_LAYERING_SIZES:
        state.image_size = NB3_SVG_LAYERING_SIZES[0]
    state.uploaded_image_gcs_uris = [gcs_uri]
    state.uploaded_image_display_urls = [create_display_url(gcs_uri)]
    state.mask_base_image_gcs_uri = ""
    state.mask_base_image_display_url = ""
    reset_mask_strokes(state)
    clear_generated_outputs(state)
    clear_interaction_chain(state)
    yield


def on_transformation_click(e: me.ClickEvent):
    """Run a suggested transformation prompt on the selected generated image."""
    state = me.state(PageState)
    app_state = me.state(AppState)

    if not state.selected_image_url:
        yield from show_snackbar(state, "Please select an image to transform.")
        return

    try:
        transformation = json.loads(e.key)
        title = transformation["title"]
        prompt = transformation["prompt"]
    except (json.JSONDecodeError, KeyError):
        yield from show_snackbar(state, "Invalid transformation data.")
        return

    element_id = f"suggested_transformation_{title.replace(' ', '_').lower()}"
    log_ui_click(
        element_id=element_id,
        page_name=app_state.current_page,
        session_id=app_state.session_id,
    )

    input_gcs_uri = https_url_to_gcs_uri(state.selected_image_url)
    state.prompt = prompt
    yield from generate_and_save(
        base_prompt=prompt,
        input_gcs_uris=[input_gcs_uri],
        use_chain=False,
    )


def on_suggest_transformations_click(e: me.ClickEvent):
    """Generate and display suggested transformations for the primary output image."""
    state = me.state(PageState)

    if not state.generated_image_urls:
        yield from show_snackbar(
            state,
            "No image available to suggest transformations for.",
        )
        return

    state.is_suggesting_transformations = True
    yield

    try:
        gcs_uri = f"gs://{state.generated_image_urls[0].replace('/media/', '')}"
        raw_transformations = generate_transformation_prompts(image_uris=[gcs_uri])
        state.suggested_transformations = [t.model_dump() for t in raw_transformations]
    except Exception as ex:
        analytics_logger.error(f"Could not generate transformation prompts: {ex}")
        state.suggested_transformations = []
        yield from show_snackbar(state, f"Failed to get suggestions: {ex}")
    finally:
        state.is_suggesting_transformations = False
        yield


def on_image_action_click(e: me.ClickEvent):
    """Run a preset image action against the selected or uploaded image."""
    state = me.state(PageState)
    app_state = me.state(AppState)

    preset = None
    all_presets = get_all_image_presets()
    for category in all_presets.values():
        found = next((p for p in category if p["key"] == e.key), None)
        if found:
            preset = found
            break

    if not preset:
        yield from show_snackbar(state, f"Unknown action: {e.key}")
        return

    input_gcs_uris = []
    user_image_uri = ""

    if state.selected_image_url:
        user_image_uri = https_url_to_gcs_uri(state.selected_image_url)
    elif state.uploaded_image_gcs_uris:
        user_image_uri = state.uploaded_image_gcs_uris[0]

    if user_image_uri:
        input_gcs_uris.append(user_image_uri)

    preset_references = preset.get("references", [])
    if preset_references:
        input_gcs_uris.extend(preset_references)

    if not input_gcs_uris:
        yield from show_snackbar(state, "Please upload or select an image first.")
        return

    log_ui_click(
        element_id=f"preset_action_{preset['key']}",
        page_name=app_state.current_page,
        session_id=app_state.session_id,
    )

    yield from generate_and_save(
        base_prompt=preset["prompt"],
        input_gcs_uris=input_gcs_uris,
        use_chain=False,
    )


def on_continue_click(e: me.ClickEvent):
    """Continue generation from the selected image (stateful NB3 chain or stateless ref)."""
    state = me.state(PageState)
    if not state.selected_image_url:
        yield from show_snackbar(state, "Please select an image to continue with.")
        return

    model_cfg = get_gemini_image_model_config(state.selected_model)
    has_multiple_results = len(state.generated_image_urls) > 1

    # Always clear stale mask edit state and suggested transformations when continuing.
    state.mask_base_image_gcs_uri = ""
    state.mask_base_image_display_url = ""
    reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    state.suggested_transformations = []

    if (
        model_cfg is not None
        and model_cfg.supports_interactions
        and state.active_interaction_id
        and not has_multiple_results
    ):
        state.nb_mode = "generate"
        state.is_chained_followup = True
        state.chained_preview_url = state.selected_image_url
        state.uploaded_image_gcs_uris = []
        state.uploaded_image_display_urls = []
    else:
        gcs_uri = https_url_to_gcs_uri(state.selected_image_url)
        clear_interaction_chain(state)
        state.nb_mode = "generate"
        state.uploaded_image_gcs_uris = [gcs_uri]
        state.uploaded_image_display_urls = [create_display_url(gcs_uri)]

    if not state.image_size:
        state.image_size = (
            model_cfg.supported_image_sizes[0]
            if model_cfg and model_cfg.supported_image_sizes
            else "1K"
        )
    # Preserve generated_has_alpha so the Chained Session preview keeps its checkerboard.
    clear_generated_outputs(state, clear_has_alpha=False)
    yield


def generate_images(e: me.ClickEvent):
    """Handle clicks on the primary Generate/Upscale/SVG/Mask Edit CTA button."""
    state = me.state(PageState)
    yield from generate_and_save(
        base_prompt=state.prompt,
        input_gcs_uris=state.uploaded_image_gcs_uris,
    )


def open_info_dialog(e: me.ClickEvent):
    """Open the About Nano Banana modal dialog."""
    state = me.state(PageState)
    state.info_dialog_open = True
    yield


def close_info_dialog(e: me.ClickEvent):
    """Close the About Nano Banana modal dialog."""
    state = me.state(PageState)
    state.info_dialog_open = False
    yield


def _find_model_for_mode(mode_param: str) -> str | None:
    """Return a model name capable of running ``mode_param``, preferring the NB3 default."""
    default_cfg = get_gemini_image_model_config(DEFAULT_GEMINI_IMAGE_MODEL_NAME)
    if (
        default_cfg
        and default_cfg.supports_interactions
        and (mode_param != "mask_edit" or default_cfg.supports_mask_edit)
    ):
        return default_cfg.model_name
    for cfg in GEMINI_IMAGE_MODELS:
        if cfg.supports_interactions and (
            mode_param != "mask_edit" or cfg.supports_mask_edit
        ):
            return cfg.model_name
    return None


def on_load(e: me.LoadEvent):
    """Handle initial page load query parameters (?mode=...&image_uri=...)."""
    state = me.state(PageState)
    mode_param = me.query_params.get("mode")
    image_uri = me.query_params.get("image_uri")

    final_gcs_uri = ""
    if image_uri:
        final_gcs_uri = image_uri
        if image_uri.startswith("https://"):
            base_url = image_uri.split("?")[0]
            final_gcs_uri = https_url_to_gcs_uri(base_url)

    if mode_param in ("upscale", "svg_layering", "mask_edit"):
        model_cfg = get_gemini_image_model_config(state.selected_model)
        needs_upgrade = (
            model_cfg is None
            or not model_cfg.supports_interactions
            or (mode_param == "mask_edit" and not model_cfg.supports_mask_edit)
        )
        if needs_upgrade:
            capable_model = _find_model_for_mode(mode_param)
            if capable_model:
                state.selected_model = capable_model
                model_cfg = get_gemini_image_model_config(capable_model)
        if (
            model_cfg
            and model_cfg.supports_interactions
            and (mode_param != "mask_edit" or model_cfg.supports_mask_edit)
        ):
            transition_nb_state(
                state,
                next_mode=mode_param,
                source_image_uri=final_gcs_uri or None,
                clear_chain=True,
            )
    elif final_gcs_uri or mode_param == "generate":
        transition_nb_state(
            state,
            next_mode="generate",
            source_image_uri=final_gcs_uri or None,
            clear_chain=True,
        )
    yield
