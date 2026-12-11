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
"""Gemini Image Generation - Nano Banana."""

import json
import re
import time
import uuid
from dataclasses import field

import mesop as me

from common.analytics import analytics_logger, log_ui_click
from common.metadata import MediaItem, add_media_item_to_firestore
from common.prompt_template_service import prompt_template_service
from common.storage import download_from_gcs, store_to_gcs
from common.utils import create_display_url, https_url_to_gcs_uri
from components.banana_button.banana_button import banana_button
from components.dialog import dialog
from components.gemini_image.controls import gemini_image_controls
from components.gemini_image.events import (
    get_on_aspect_ratio_change,
    get_on_background_change,
    get_on_custom_height_blur,
    get_on_custom_width_blur,
    get_on_image_search_change,
    get_on_image_size_change,
    get_on_include_thoughts_change,
    get_on_model_select,
    get_on_nb_mode_change,
    get_on_num_images_change,
    get_on_output_mime_type_change,
    get_on_preview_backdrop_change,
    get_on_prompt_blur,
    get_on_search_change,
    get_on_thinking_level_change,
    get_on_thumbnail_click,
    get_on_use_custom_dimensions_change,
)
from components.gemini_image.gallery import gemini_image_gallery
from components.header import header
from components.image_thumbnail import image_thumbnail
from components.library.events import LibrarySelectionChangeEvent
from components.library.library_chooser_button import library_chooser_button
from components.mask_editor.mask_editor import mask_editor
from components.page_scaffold import page_frame, page_scaffold
from components.pill import pill
from components.snackbar import snackbar
from components.styles import get_checkerboard_background
from components.svg_icon.svg_icon import svg_icon
from config.banana_presets import IMAGE_ACTION_PRESETS
from config.default import Default
from config.gemini_image_models import (
    GEMINI_IMAGE_MODELS,
    MAX_CUSTOM_DIMENSION,
    MIN_CUSTOM_DIMENSION,
    NB3_MASK_EDIT_SIZES,
    NB3_SVG_LAYERING_SIZES,
    get_gemini_image_model_config,
    parse_custom_dimensions,
)
from models.gemini import (
    decode_mask_data_url,
    ensure_opaque_base_image_png,
    generate_image_from_prompt_and_images,
    generate_transformation_prompts,
    normalize_binary_mask_png,
)
from models.upscale import get_image_resolution
from services.c2pa_service import c2pa_service
from state.state import AppState

CHIP_STYLE = me.Style(
    padding=me.Padding(top=4, right=12, bottom=4, left=12),
    border_radius=8,
    font_size=14,
    height=32,
)


def get_all_image_presets():
    """Loads dynamic templates and merges them with static presets."""
    # Start with a deep copy of the hardcoded presets
    # to ensure backward compatibility and avoid mutating the original
    all_presets = {k: [p.copy() for p in v] for k, v in IMAGE_ACTION_PRESETS.items()}

    try:
        # Load dynamic templates of type 'image'
        dynamic_templates = prompt_template_service.load_templates(
            config_path="config/image_prompt_templates.json",
            template_type="image",
        )

        for template in dynamic_templates:
            t_dict = template.model_dump()
            # Normalize category to lowercase to match keys in IMAGE_ACTION_PRESETS
            category = t_dict.get("category", "custom").lower()

            if category not in all_presets:
                all_presets[category] = []

            # Check for duplicates by key to avoid showing the same action twice
            existing_keys = {p["key"] for p in all_presets[category]}
            if t_dict["key"] not in existing_keys:
                all_presets[category].append(t_dict)

    except Exception as e:
        analytics_logger.error(f"Error loading dynamic prompt templates: {e}")

    return all_presets


@me.stateclass
class PageState:
    """Gemini Image Generation Page State"""

    selected_model: str = Default().GEMINI_IMAGE_GEN_MODEL
    uploaded_image_gcs_uris: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    uploaded_image_display_urls: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    prompt: str = ""
    generated_image_urls: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    generated_gcs_uris: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    generated_image_captions: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    generated_resolution: str = ""
    is_generating: bool = False
    generation_complete: bool = False
    generation_time: float = 0.0
    selected_image_url: str = ""
    show_snackbar: bool = False
    snackbar_message: str = ""
    previous_media_item_id: str | None = None  # For linking generation sequences
    aspect_ratio: str = "1:1"
    image_size: str = "1K"
    use_custom_dimensions: bool = False
    custom_width: str = "1536"
    custom_height: str = "768"
    output_mime_type: str = "image/png"
    nb_mode: str = "generate"
    background: str = "auto"
    preview_backdrop: str = "checkerboard"
    generated_has_alpha: bool = False
    generated_svg_uri: str = ""
    generated_svg_layer_count: int = 0
    mask_base_image_gcs_uri: str = ""
    mask_base_image_display_url: str = ""
    mask_data_url: str = ""
    mask_dimensions: str = ""
    mask_has_strokes: bool = False
    mask_coverage_pct: float = 0.0
    mask_reset_token: int = 0
    show_mask_editor_canvas: bool = True
    active_interaction_id: str = ""
    chain_turn_count: int = 0
    is_chained_followup: bool = False
    chained_preview_url: str = ""
    num_images_to_generate: int = 0
    suggested_transformations: list[dict] = field(default_factory=list)  # pylint: disable=invalid-field-call
    is_suggesting_transformations: bool = False
    use_search: bool = False
    use_image_search: bool = False
    include_thoughts: bool = False
    thinking_level: str = "HIGH"
    thoughts: str = ""
    grounding_info: str = ""
    c2pa_manifests: dict[str, str] = field(
        default_factory=dict,
    )  # Store as dict of strings (url -> json_str)

    info_dialog_open: bool = False
    initial_load_complete: bool = False


on_aspect_ratio_change = get_on_aspect_ratio_change(PageState)
on_image_size_change = get_on_image_size_change(PageState)
on_use_custom_dimensions_change = get_on_use_custom_dimensions_change(PageState)
on_custom_width_blur = get_on_custom_width_blur(PageState)
on_custom_height_blur = get_on_custom_height_blur(PageState)
on_output_mime_type_change = get_on_output_mime_type_change(PageState)
on_background_change = get_on_background_change(PageState)
on_preview_backdrop_change = get_on_preview_backdrop_change(PageState)
on_nb_mode_change = get_on_nb_mode_change(PageState)
on_num_images_change = get_on_num_images_change(PageState)
on_search_change = get_on_search_change(PageState)
on_image_search_change = get_on_image_search_change(PageState)
on_include_thoughts_change = get_on_include_thoughts_change(PageState)
on_thinking_level_change = get_on_thinking_level_change(PageState)
on_model_select = get_on_model_select(PageState)
on_prompt_blur = get_on_prompt_blur(PageState)
on_thumbnail_click = get_on_thumbnail_click(PageState)


with open("config/about_content.json") as f:
    about_content = json.load(f)
    NANO_BANANA_INFO = next(
        (
            s
            for s in about_content["sections"]
            if s.get("id") == "gemini_image_generation"
        ),
        None,
    )


def gemini_image_gen_page_content():
    """Renders the main UI for the Gemini Image Generation page."""
    state = me.state(PageState)
    app_state = me.state(AppState)
    current_model_name = state.selected_model
    model_config = get_gemini_image_model_config(current_model_name)

    if state.info_dialog_open:
        with dialog(is_open=state.info_dialog_open):  # pylint: disable=not-context-manager
            me.text(f"About {NANO_BANANA_INFO['title']}", type="headline-6")
            me.markdown(NANO_BANANA_INFO["description"])
            me.divider()
            me.text("Current Settings", type="headline-6")
            me.text(f"Model: {model_config.model_name}")
            with me.box(style=me.Style(margin=me.Margin(top=16))):
                me.button("Close", on_click=close_info_dialog, type="flat")

    with page_frame():  # pylint: disable=E1129
        header(
            "Gemini Image Generation",
            "spark",
            show_info_button=True,
            on_info_click=open_info_dialog,
        )

        with me.box(style=me.Style(display="flex", flex_direction="row", gap=16)):
            # Left column (controls)
            with me.box(
                style=me.Style(
                    width=400,
                    background=me.theme_var("surface-container-lowest"),
                    padding=me.Padding.all(16),
                    border_radius=12,
                ),
            ):
                with me.box(
                    style=me.Style(
                        display="flex",
                        flex_direction="row",
                        flex_wrap="wrap",
                        gap=12,
                        margin=me.Margin(bottom=16),
                        justify_content="center",
                    ),
                ):
                    for model in GEMINI_IMAGE_MODELS:
                        is_selected = state.selected_model == model.model_name
                        banana_button(
                            selected=is_selected,
                            badge=model.button_label,
                            label=model.display_name,
                            model_name=model.model_name,
                            on_click=on_model_select,
                        )

                supports_interactions = bool(
                    model_config and model_config.supports_interactions,
                )
                supports_mask_edit = bool(
                    model_config and model_config.supports_mask_edit,
                )
                supported_tasks = (
                    list(model_config.supported_tasks)
                    if model_config and model_config.supported_tasks
                    else []
                )
                effective_nb_mode = (
                    state.nb_mode if supports_interactions else "generate"
                )
                if effective_nb_mode == "mask_edit" and not supports_mask_edit:
                    effective_nb_mode = "generate"
                is_upscale_mode = effective_nb_mode == "upscale"
                is_svg_mode = effective_nb_mode == "svg_layering"
                is_mask_edit_mode = effective_nb_mode == "mask_edit"

                if supports_interactions:
                    mode_buttons = [
                        me.ButtonToggleButton(
                            label="Generate"
                            if supports_mask_edit
                            else "Generate / Edit",
                            value="generate",
                        ),
                    ]
                    if "upscale" in supported_tasks:
                        mode_buttons.append(
                            me.ButtonToggleButton(
                                label="Upscale",
                                value="upscale",
                            ),
                        )
                    if "svg_layering" in supported_tasks:
                        mode_buttons.append(
                            me.ButtonToggleButton(
                                label="Layered SVG",
                                value="svg_layering",
                            ),
                        )
                    if supports_mask_edit:
                        mode_buttons.append(
                            me.ButtonToggleButton(
                                label="Mask Edit",
                                value="mask_edit",
                            ),
                        )
                    with me.box(
                        style=me.Style(
                            display="flex",
                            justify_content="center",
                            margin=me.Margin(bottom=16),
                        ),
                    ):
                        me.button_toggle(
                            value=effective_nb_mode,
                            buttons=mode_buttons,
                            on_change=on_nb_mode_change,
                            hide_selection_indicator=True,
                        )

                if (
                    not is_upscale_mode
                    and not is_svg_mode
                    and not is_mask_edit_mode
                    and state.is_chained_followup
                    and state.active_interaction_id
                ):
                    with me.box(
                        style=me.Style(
                            display="flex",
                            flex_direction="row",
                            align_items="center",
                            justify_content="space-between",
                            gap=12,
                            padding=me.Padding.all(10),
                            margin=me.Margin(bottom=16),
                            border_radius=10,
                            background=me.theme_var("surface-container-high"),
                            border=me.Border.all(
                                me.BorderSide(
                                    width=1,
                                    style="solid",
                                    color=me.theme_var("outline-variant"),
                                ),
                            ),
                        ),
                    ):
                        with me.box(
                            style=me.Style(
                                display="flex",
                                flex_direction="row",
                                align_items="center",
                                gap=10,
                            ),
                        ):
                            if state.chained_preview_url:
                                me.image(
                                    src=state.chained_preview_url,
                                    style=me.Style(
                                        width=44,
                                        height=44,
                                        border_radius=6,
                                        object_fit="cover",
                                        background=get_checkerboard_background(
                                            app_state.theme_mode,
                                        )
                                        if state.generated_has_alpha
                                        else None,
                                    ),
                                )
                            with me.box(
                                style=me.Style(
                                    display="flex",
                                    flex_direction="column",
                                    gap=2,
                                ),
                            ):
                                me.text(
                                    f"Chained Session · Turn {state.chain_turn_count + 1}",
                                    style=me.Style(font_size=13, font_weight="bold"),
                                )
                                me.text(
                                    "Stateful Interactions API context active",
                                    style=me.Style(
                                        font_size=11,
                                        color=me.theme_var("on-surface-variant"),
                                    ),
                                )
                        me.button(
                            "New Session",
                            on_click=on_unchain_click,
                            type="stroked",
                            style=CHIP_STYLE,
                        )

                if is_upscale_mode:
                    instruction_text = (
                        "Upload or choose an image to upscale natively (2K, 4K, or 8K)"
                    )
                elif is_svg_mode:
                    instruction_text = (
                        "Describe an illustration, logo, or poster to generate an editable layered SVG (+ PNG preview)"
                    )
                elif is_mask_edit_mode:
                    instruction_text = (
                        "Select a base image, paint the region to edit on the right, and describe your edit"
                    )
                elif state.is_chained_followup and state.active_interaction_id:
                    instruction_text = (
                        "Describe your next edit (optionally add extra reference media)"
                    )
                else:
                    instruction_text = "Type a prompt or add images and a prompt"

                me.text(
                    instruction_text,
                    style=me.Style(
                        margin=me.Margin(bottom=16),
                    ),
                )
                max_input_images = (
                    1
                    if is_upscale_mode
                    else (model_config.max_input_images if model_config else 3)
                )
                upload_disabled = len(state.uploaded_image_gcs_uris) >= max_input_images
                default_mimes = [
                    "image/jpeg",
                    "image/png",
                    "image/webp",
                    "application/pdf",
                ]
                accepted_mimes = (
                    model_config.supported_input_mime_types
                    if model_config
                    else default_mimes
                )
                image_only_mimes = [
                    m for m in accepted_mimes if m.startswith("image/")
                ] or ["image/png", "image/jpeg", "image/webp"]
                if is_upscale_mode:
                    accepted_mimes = image_only_mimes

                if is_mask_edit_mode:
                    with me.box(
                        style=me.Style(
                            display="flex",
                            flex_direction="row",
                            gap=12,
                            margin=me.Margin(bottom=12),
                            justify_content="center",
                        ),
                    ):
                        me.uploader(
                            key="mask_base_uploader",
                            label="Upload Base Image",
                            on_upload=on_mask_base_upload,
                            multiple=False,
                            accepted_file_types=image_only_mimes,
                            style=me.Style(width="100%"),
                        )
                        library_chooser_button(
                            key="mask_base_library_chooser",
                            on_library_select=on_mask_base_library_select,
                            button_label="Choose Base",
                            media_type=["images"],
                        )
                    if state.mask_base_image_display_url:
                        with me.box(
                            style=me.Style(
                                display="flex",
                                flex_direction="row",
                                align_items="center",
                                gap=12,
                                padding=me.Padding.all(10),
                                margin=me.Margin(bottom=12),
                                border_radius=10,
                                background=me.theme_var("surface-container-low"),
                                border=me.Border.all(
                                    me.BorderSide(
                                        width=1,
                                        style="solid",
                                        color=me.theme_var("outline-variant"),
                                    ),
                                ),
                            ),
                        ):
                            image_thumbnail(
                                image_uri=state.mask_base_image_display_url,
                                index=0,
                                on_remove=on_remove_mask_base,
                                icon_size=18,
                            )
                            with me.box(
                                style=me.Style(
                                    display="flex",
                                    flex_direction="column",
                                    gap=6,
                                ),
                            ):
                                me.text(
                                    "Base Image Loaded",
                                    style=me.Style(font_size=13, font_weight="bold"),
                                )
                                if state.mask_has_strokes:
                                    mask_label = (
                                        f"Mask ready · {state.mask_coverage_pct:.1f}%"
                                    )
                                    pill(label=mask_label, pill_type="svg")
                                else:
                                    me.text(
                                        "Paint a mask in the canvas →",
                                        style=me.Style(
                                            font_size=12,
                                            color=me.theme_var("on-surface-variant"),
                                        ),
                                    )
                    with me.box(style=me.Style(margin=me.Margin(bottom=16))):
                        with me.expansion_panel(
                            title=(
                                f"Reference Media ({len(state.uploaded_image_gcs_uris)})"
                                if state.uploaded_image_gcs_uris
                                else "Reference Media (Optional)"
                            ),
                            icon="add_photo_alternate",
                        ):
                            with me.box(
                                style=me.Style(
                                    display="flex",
                                    flex_direction="row",
                                    gap=12,
                                    margin=me.Margin(bottom=12),
                                    justify_content="center",
                                ),
                            ):
                                me.uploader(
                                    key="mask_ref_uploader",
                                    label="Upload Ref",
                                    on_upload=on_upload,
                                    multiple=True,
                                    accepted_file_types=accepted_mimes,
                                    style=me.Style(width="100%"),
                                    disabled=upload_disabled,
                                )
                                library_chooser_button(
                                    key="mask_ref_library_chooser",
                                    on_library_select=on_library_select,
                                    button_label="Choose Ref",
                                    disabled=upload_disabled,
                                )
                            if state.uploaded_image_gcs_uris:
                                with me.box(
                                    style=me.Style(
                                        display="flex",
                                        flex_wrap="wrap",
                                        gap=10,
                                        justify_content="center",
                                    ),
                                ):
                                    for i, uri in enumerate(
                                        state.uploaded_image_display_urls,
                                    ):
                                        image_thumbnail(
                                            image_uri=uri,
                                            index=i,
                                            on_remove=on_remove_image,
                                            icon_size=18,
                                        )
                else:
                    with me.box(
                        style=me.Style(
                            display="flex",
                            flex_direction="row",
                            gap=16,
                            margin=me.Margin(bottom=16),
                            justify_content="center",
                        ),
                    ):
                        me.uploader(
                            label="Upload Image" if is_upscale_mode else "Upload Media",
                            on_upload=on_upload,
                            multiple=not is_upscale_mode,
                            accepted_file_types=accepted_mimes,
                            style=me.Style(width="100%"),
                            disabled=upload_disabled,
                        )
                        library_chooser_button(
                            key="reference_library_chooser",
                            on_library_select=on_library_select,
                            button_label="Choose from Library",
                            disabled=upload_disabled,
                        )
                    if state.uploaded_image_gcs_uris:
                        with me.box(
                            style=me.Style(
                                display="flex",
                                flex_wrap="wrap",
                                gap=10,
                                justify_content="center",
                                margin=me.Margin(bottom=16),
                            ),
                        ):
                            for i, uri in enumerate(state.uploaded_image_display_urls):
                                image_thumbnail(
                                    image_uri=uri,
                                    index=i,
                                    on_remove=on_remove_image,
                                    icon_size=18,
                                )
                if not is_upscale_mode:
                    me.textarea(
                        label="Edit Prompt" if is_mask_edit_mode else "Prompt",
                        rows=3,
                        max_rows=14,
                        autosize=True,
                        on_blur=on_prompt_blur,
                        value=state.prompt,
                        style=me.Style(width="100%", margin=me.Margin(bottom=16)),
                    )

                gemini_image_controls(
                    state=state,
                    model_config=model_config,
                    on_aspect_ratio_change=on_aspect_ratio_change,
                    on_image_size_change=on_image_size_change,
                    on_num_images_change=on_num_images_change,
                    on_search_change=on_search_change,
                    on_image_search_change=on_image_search_change,
                    on_include_thoughts_change=on_include_thoughts_change,
                    on_thinking_level_change=on_thinking_level_change,
                    on_use_custom_dimensions_change=on_use_custom_dimensions_change,
                    on_custom_width_blur=on_custom_width_blur,
                    on_custom_height_blur=on_custom_height_blur,
                    on_output_mime_type_change=on_output_mime_type_change,
                    on_background_change=on_background_change,
                    nb_mode=effective_nb_mode,
                )

                with me.box(
                    style=me.Style(
                        display="flex",
                        flex_direction="row",
                        align_items="center",
                        gap=16,
                    ),
                ):
                    if state.is_generating:
                        with me.content_button(type="raised", disabled=True):
                            with me.box(
                                style=me.Style(
                                    display="flex",
                                    flex_direction="row",
                                    align_items="center",
                                    gap=8,
                                ),
                            ):
                                me.progress_spinner(diameter=20, stroke_width=3)
                                if is_upscale_mode:
                                    generating_label = "Upscaling Image..."
                                elif is_svg_mode:
                                    generating_label = "Generating Layered SVG..."
                                elif is_mask_edit_mode:
                                    generating_label = "Applying Mask Edit..."
                                else:
                                    generating_label = "Generating Images..."
                                me.text(generating_label)
                    else:
                        if is_upscale_mode:
                            cta_label = "Upscale Image"
                        elif is_svg_mode:
                            cta_label = "Generate Layered SVG"
                        elif is_mask_edit_mode:
                            cta_label = "Apply Mask Edit"
                        elif state.is_chained_followup and state.active_interaction_id:
                            cta_label = "Continue Session"
                        else:
                            cta_label = "Generate Images"
                        cta_disabled = (
                            (is_upscale_mode and not state.uploaded_image_gcs_uris)
                            or (
                                is_mask_edit_mode
                                and (
                                    not state.mask_base_image_gcs_uri
                                    or not state.mask_has_strokes
                                )
                            )
                        )
                        me.button(
                            cta_label,
                            on_click=generate_images,
                            type="raised",
                            disabled=cta_disabled,
                        )
                        with me.content_button(on_click=on_clear_click, type="icon"):
                            me.icon("delete_sweep")

                    if state.generation_complete and state.generation_time > 0:
                        me.text(
                            f"{state.generation_time:.2f} seconds",
                            style=me.Style(font_size=12),
                        )

                # Actions row (raster previews only; never route raw .svg to raster tools)
                if (
                    state.generated_image_urls
                    and state.selected_image_url
                    and not state.selected_image_url.split("?", 1)[0]
                    .lower()
                    .endswith(".svg")
                ):
                    is_transparent_result = bool(
                        state.generated_has_alpha
                        or state.background == "transparent",
                    )
                    with me.box(
                        style=me.Style(
                            display="flex",
                            flex_direction="column",
                            gap=16,
                            margin=me.Margin(top=16),
                        ),
                    ):
                        me.text("Actions", type="headline-5")
                        with me.box(
                            style=me.Style(
                                display="flex",
                                flex_direction="row",
                                align_items="center",
                                gap=16,
                            ),
                        ):
                            me.image(
                                src=state.selected_image_url,
                                style=me.Style(
                                    width=100,
                                    height=100,
                                    border_radius=8,
                                    object_fit="cover",
                                    background=get_checkerboard_background(
                                        app_state.theme_mode,
                                    )
                                    if is_transparent_result
                                    else None,
                                ),
                            )
                            with me.box(
                                style=me.Style(
                                    display="flex",
                                    flex_direction="column",
                                    align_items="stretch",
                                    gap=8,
                                ),
                            ):
                                me.button(
                                    "Continue",
                                    on_click=on_continue_click,
                                    type="stroked",
                                )
                                if supports_interactions:
                                    me.button(
                                        "Upscale",
                                        on_click=on_upscale_selected_click,
                                        type="stroked",
                                    )
                                if supports_mask_edit:
                                    me.button(
                                        "Mask Output"
                                        if is_mask_edit_mode
                                        else "Mask Edit",
                                        on_click=on_mask_edit_selected_click,
                                        type="stroked",
                                    )
                            # Stack the video actions so the row fits the narrow
                            # left panel.
                            with me.box(
                                style=me.Style(
                                    display="flex",
                                    flex_direction="column",
                                    align_items="stretch",
                                    gap=8,
                                ),
                            ):
                                omni_button(
                                    gcs_uri=https_url_to_gcs_uri(
                                        state.selected_image_url,
                                    ),
                                )
                                veo_button(
                                    gcs_uri=https_url_to_gcs_uri(
                                        state.selected_image_url,
                                    ),
                                )

                # Image presets
                if not is_upscale_mode and not is_svg_mode and not is_mask_edit_mode and (
                    state.generated_image_urls or state.uploaded_image_gcs_uris
                ):
                    with me.box(
                        style=me.Style(
                            display="flex",
                            flex_direction="column",
                            gap=8,  # Reduced gap for tighter category spacing
                            margin=me.Margin(top=16),
                        ),
                    ):
                        # me.text("Image Presets", style=me.Style(font_weight="bold"))

                        all_presets = get_all_image_presets()

                        for category_name, presets in all_presets.items():
                            if not presets:
                                continue

                            me.text(
                                f"{category_name.capitalize()} Actions",
                                style=me.Style(
                                    font_size=14,
                                    margin=me.Margin(top=8),
                                ),
                            )
                            with me.box(
                                style=me.Style(
                                    display="flex",
                                    flex_direction="row",
                                    align_items="center",
                                    gap=8,  # Reduced gap
                                    flex_wrap="wrap",
                                ),
                            ):
                                for preset in presets:
                                    label = preset.get("label") or preset["key"]
                                    me.button(
                                        label,
                                        on_click=on_image_action_click,
                                        type="stroked",
                                        key=preset["key"],
                                        style=CHIP_STYLE,
                                    )

                # Suggest transformations button
                if (
                    not is_upscale_mode
                    and not is_svg_mode
                    and not is_mask_edit_mode
                    and state.generation_complete
                    and not state.suggested_transformations
                    and state.generated_image_urls
                ):
                    with me.box(style=me.Style(margin=me.Margin(top=16))):
                        if state.is_suggesting_transformations:
                            with me.content_button(disabled=True, style=CHIP_STYLE):
                                with me.box(
                                    style=me.Style(
                                        display="flex",
                                        flex_direction="row",
                                        align_items="center",
                                        gap=8,
                                    ),
                                ):
                                    me.progress_spinner(diameter=20, stroke_width=3)
                                    me.text("Suggesting...")
                        else:
                            me.button(
                                "Suggest Transformations",
                                on_click=on_suggest_transformations_click,
                                # type="stroked",
                                style=CHIP_STYLE,
                            )

                # Suggested transformations
                if state.suggested_transformations:
                    with me.box(
                        style=me.Style(
                            display="flex",
                            flex_direction="row",
                            gap=16,
                            margin=me.Margin(top=16),
                        ),
                    ):
                        # me.text("Suggested Transformations", style=me.Style(font_weight="bold"))
                        with me.box(
                            style=me.Style(
                                display="flex",
                                flex_direction="column",
                                align_items="flex-start",
                                gap=8,
                            ),
                        ):
                            for transformation in state.suggested_transformations:
                                with me.content_button(
                                    on_click=on_transformation_click,
                                    key=json.dumps(transformation),
                                    type="stroked",
                                    style=CHIP_STYLE,
                                ):
                                    with me.box(
                                        style=me.Style(
                                            display="flex",
                                            flex_direction="row",
                                            align_items="center",
                                            gap=8,
                                        ),
                                    ):
                                        svg_icon(icon_name="image_edit_auto")
                                        me.text(transformation["title"])

            # Right column (mask editor canvas or generated images)
            with me.box(
                style=me.Style(
                    flex_grow=1,
                    display="flex",
                    flex_direction="column",
                    align_items="center",
                    justify_content="flex-start" if is_mask_edit_mode else "center",
                    border_radius=12,
                    padding=me.Padding.all(16),
                    min_height=400,
                    min_width=0,
                ),
            ):
                if is_mask_edit_mode:
                    if state.mask_base_image_display_url and (
                        state.show_mask_editor_canvas
                        or not state.generated_image_urls
                    ):
                        if state.generated_image_urls:
                            with me.box(
                                style=me.Style(
                                    width="100%",
                                    display="flex",
                                    flex_direction="row",
                                    align_items="center",
                                    justify_content="space-between",
                                    margin=me.Margin(bottom=12),
                                ),
                            ):
                                me.text(
                                    "Mask Editor Canvas",
                                    type="headline-6",
                                )
                                me.button(
                                    "View Latest Result",
                                    on_click=on_view_mask_result_click,
                                    type="stroked",
                                    style=CHIP_STYLE,
                                )
                        mask_editor(
                            base_image_url=state.mask_base_image_display_url,
                            initial_mask_data_url=state.mask_data_url,
                            reset_token=state.mask_reset_token,
                            on_mask_change=on_mask_change,
                            key="nb3_mask_editor",
                        )
                    elif state.generated_image_urls:
                        with me.box(
                            style=me.Style(
                                width="100%",
                                display="flex",
                                flex_direction="row",
                                align_items="center",
                                justify_content="space-between",
                                flex_wrap="wrap",
                                gap=8,
                                margin=me.Margin(bottom=12),
                            ),
                        ):
                            me.text("Mask Edit Result", type="headline-6")
                            with me.box(
                                style=me.Style(
                                    display="flex",
                                    flex_direction="row",
                                    gap=8,
                                ),
                            ):
                                me.button(
                                    "Back to Mask Canvas",
                                    on_click=on_toggle_mask_canvas_click,
                                    type="stroked",
                                    style=CHIP_STYLE,
                                )
                                me.button(
                                    "Mask This Output",
                                    on_click=on_mask_edit_selected_click,
                                    type="stroked",
                                    style=CHIP_STYLE,
                                )
                        gemini_image_gallery(
                            state=state,
                            app_state=app_state,
                            on_thumbnail_click=on_thumbnail_click,
                            custom_placeholder_icon="banana",
                            on_preview_backdrop_change=on_preview_backdrop_change,
                        )
                    else:
                        with me.box(
                            style=me.Style(
                                width="100%",
                                flex_grow=1,
                                display="flex",
                                flex_direction="column",
                                align_items="center",
                                justify_content="center",
                                gap=12,
                                padding=me.Padding.all(32),
                                border_radius=12,
                                background=me.theme_var("surface-container-low"),
                                border=me.Border.all(
                                    me.BorderSide(
                                        width=1,
                                        style="dashed",
                                        color=me.theme_var("outline-variant"),
                                    ),
                                ),
                            ),
                        ):
                            me.icon(
                                "brush",
                                style=me.Style(
                                    font_size=64,
                                    color=me.theme_var("primary"),
                                ),
                            )
                            me.text("Interactive Mask Editor", type="headline-6")
                            me.text(
                                "Upload or choose a Base Image in the left panel to paint a binary edit mask.",
                                style=me.Style(
                                    font_size=14,
                                    color=me.theme_var("on-surface-variant"),
                                    text_align="center",
                                    max_width=420,
                                ),
                            )
                else:
                    gemini_image_gallery(
                        state=state,
                        app_state=app_state,
                        on_thumbnail_click=on_thumbnail_click,
                        custom_placeholder_icon="banana",
                        on_preview_backdrop_change=on_preview_backdrop_change,
                    )
        snackbar(is_visible=state.show_snackbar, label=state.snackbar_message)


def on_upload(e: me.UploadEvent):
    """Handles file uploads, stores them in GCS, and updates the state."""
    state = me.state(PageState)
    current_model_name = state.selected_model
    model_config = get_gemini_image_model_config(current_model_name)
    is_upscale = bool(
        model_config
        and model_config.supports_interactions
        and state.nb_mode == "upscale",
    )
    max_input_images = (
        1 if is_upscale else (model_config.max_input_images if model_config else 3)
    )

    # Determine how many new images can be uploaded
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
            f"You can upload a maximum of {max_input_images} images. Some files were not uploaded.",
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
    """Appends a selected library image's GCS URI to the list of uploaded images."""
    state = me.state(PageState)
    current_model_name = state.selected_model
    model_config = get_gemini_image_model_config(current_model_name)
    is_upscale = bool(
        model_config
        and model_config.supports_interactions
        and state.nb_mode == "upscale",
    )
    max_input_images = (
        1 if is_upscale else (model_config.max_input_images if model_config else 3)
    )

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
    """Removes an image from the `uploaded_image_gcs_uris` list based on its index."""
    state = me.state(PageState)
    del state.uploaded_image_gcs_uris[int(e.key)]
    del state.uploaded_image_display_urls[int(e.key)]
    yield


def _reset_mask_strokes(state: PageState) -> None:
    """Reset painted mask stroke data and trigger canvas reset."""
    state.mask_data_url = ""
    state.mask_dimensions = ""
    state.mask_has_strokes = False
    state.mask_coverage_pct = 0.0
    state.mask_reset_token += 1


def _parse_resolution_dims(resolution_str: str | None) -> tuple[int, int] | None:
    """Parse an arbitrary ``WIDTHxHEIGHT`` resolution string into ``(w, h)``."""
    if not resolution_str:
        return None
    match = re.match(r"^(\d+)[xX](\d+)$", resolution_str.strip())
    if not match:
        return None
    w, h = int(match.group(1)), int(match.group(2))
    if w <= 0 or h <= 0:
        return None
    return w, h


def on_mask_base_upload(e: me.UploadEvent):
    """Upload a base image for interactive binary mask editing."""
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
    _reset_mask_strokes(state)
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
    _reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    yield


def on_remove_mask_base(e: me.ClickEvent):
    """Remove the loaded base image and clear the mask canvas."""
    state = me.state(PageState)
    state.mask_base_image_gcs_uri = ""
    state.mask_base_image_display_url = ""
    _reset_mask_strokes(state)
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
    """Promote the selected generated image into NB3 Mask Edit mode."""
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
    _reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    state.generated_image_urls = []
    state.generated_gcs_uris = []
    state.generated_image_captions = []
    state.generated_resolution = ""
    state.generated_has_alpha = False
    state.generated_svg_uri = ""
    state.generated_svg_layer_count = 0
    state.selected_image_url = ""
    state.generation_time = 0.0
    state.generation_complete = False
    state.thoughts = ""
    state.grounding_info = ""
    state.c2pa_manifests = {}
    state.active_interaction_id = ""
    state.chain_turn_count = 0
    state.is_chained_followup = False
    state.chained_preview_url = ""
    yield


def on_clear_click(e: me.ClickEvent):
    """Resets the entire page state to its initial values, clearing all inputs and outputs."""
    state = me.state(PageState)
    state.generated_image_urls = []
    state.generated_gcs_uris = []
    state.generated_image_captions = []
    state.generated_resolution = ""
    state.generated_has_alpha = False
    state.generated_svg_uri = ""
    state.generated_svg_layer_count = 0
    state.mask_base_image_gcs_uri = ""
    state.mask_base_image_display_url = ""
    _reset_mask_strokes(state)
    state.show_mask_editor_canvas = True
    state.prompt = ""
    state.uploaded_image_gcs_uris = []
    state.uploaded_image_display_urls = []
    state.selected_image_url = ""
    state.generation_time = 0.0
    state.generation_complete = False
    state.previous_media_item_id = None  # Reset the chain
    state.active_interaction_id = ""
    state.chain_turn_count = 0
    state.is_chained_followup = False
    state.chained_preview_url = ""
    state.num_images_to_generate = 0
    state.suggested_transformations = []
    state.thoughts = ""
    state.grounding_info = ""
    state.c2pa_manifests = {}
    yield


def on_unchain_click(e: me.ClickEvent):
    """Breaks the active stateful Interactions API session without clearing inputs."""
    state = me.state(PageState)
    state.active_interaction_id = ""
    state.chain_turn_count = 0
    state.is_chained_followup = False
    state.chained_preview_url = ""
    yield


def on_upscale_selected_click(e: me.ClickEvent):
    """Promotes the selected generated image into native NB3 Upscale mode."""
    state = me.state(PageState)
    if not state.selected_image_url:
        yield from show_snackbar(state, "Please select an image to upscale.")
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
    state.generated_image_urls = []
    state.generated_gcs_uris = []
    state.generated_image_captions = []
    state.generated_resolution = ""
    state.generated_has_alpha = False
    state.generated_svg_uri = ""
    state.generated_svg_layer_count = 0
    state.selected_image_url = ""
    state.generation_time = 0.0
    state.generation_complete = False
    state.thoughts = ""
    state.grounding_info = ""
    state.c2pa_manifests = {}
    state.active_interaction_id = ""
    state.chain_turn_count = 0
    state.is_chained_followup = False
    state.chained_preview_url = ""
    yield


def on_transformation_click(e: me.ClickEvent):
    """Handles clicks on suggested transformation buttons."""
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

    # Log the click event for analytics
    element_id = f"suggested_transformation_{title.replace(' ', '_').lower()}"
    log_ui_click(
        element_id=element_id,
        page_name=app_state.current_page,
        session_id=app_state.session_id,
    )

    input_gcs_uri = https_url_to_gcs_uri(state.selected_image_url)

    # The transformation uses the selected image as the sole input
    # and the button's key as the prompt.
    state.prompt = prompt  # Update the main prompt box for clarity
    yield from _generate_and_save(
        base_prompt=prompt,
        input_gcs_uris=[input_gcs_uri],
        use_chain=False,
    )


def on_suggest_transformations_click(e: me.ClickEvent):
    """Generates and displays suggested transformations for the primary generated image."""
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
        # Use the first generated image to get suggestions
        gcs_uri = f"gs://{state.generated_image_urls[0].replace('/media/', '')}"
        raw_transformations = generate_transformation_prompts(image_uris=[gcs_uri])
        # Convert Pydantic objects to dicts for state
        state.suggested_transformations = [t.model_dump() for t in raw_transformations]
    except Exception as ex:
        analytics_logger.error(f"Could not generate transformation prompts: {ex}")
        state.suggested_transformations = []
        yield from show_snackbar(state, f"Failed to get suggestions: {ex}")
    finally:
        state.is_suggesting_transformations = False
        yield


def on_image_action_click(e: me.ClickEvent):
    """Handles clicks on image action buttons, triggering a new generation."""
    state = me.state(PageState)
    app_state = me.state(AppState)

    # Find the preset that was clicked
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

    # Assemble the list of input URIs, starting with the user's image
    input_gcs_uris = []
    user_image_uri = ""

    # Prioritize the selected generated image
    if state.selected_image_url:
        user_image_uri = https_url_to_gcs_uri(state.selected_image_url)
    # Fallback to the first uploaded image
    elif state.uploaded_image_gcs_uris:
        user_image_uri = state.uploaded_image_gcs_uris[0]

    if user_image_uri:
        input_gcs_uris.append(user_image_uri)

    # Add reference images from the preset, if they exist
    preset_references = preset.get("references", [])
    if preset_references:
        input_gcs_uris.extend(preset_references)

    # If there are no images at all (neither from user nor preset), show an error
    if not input_gcs_uris:
        yield from show_snackbar(state, "Please upload or select an image first.")
        return

    # Log the click event for analytics
    log_ui_click(
        element_id=f"preset_action_{preset['key']}",
        page_name=app_state.current_page,
        session_id=app_state.session_id,
    )

    # The action now uses the combined list of images
    yield from _generate_and_save(
        base_prompt=preset["prompt"],
        input_gcs_uris=input_gcs_uris,
        use_chain=False,
    )


def on_continue_click(e: me.ClickEvent):
    """Uses the currently selected generated image to continue generation.

    On Interactions-capable models (Nano Banana 3) with an active interaction ID,
    this enters a stateful multi-turn follow-up via ``previous_interaction_id``
    without re-uploading the previous image. Legacy models keep stateless
    image-reference continuation.
    """
    state = me.state(PageState)
    if not state.selected_image_url:
        yield from show_snackbar(state, "Please select an image to continue with.")
        return

    model_cfg = get_gemini_image_model_config(state.selected_model)
    if (
        model_cfg is not None
        and model_cfg.supports_interactions
        and state.active_interaction_id
    ):
        state.nb_mode = "generate"
        state.is_chained_followup = True
        state.chained_preview_url = state.selected_image_url
        state.uploaded_image_gcs_uris = []
        state.uploaded_image_display_urls = []
    else:
        gcs_uri = https_url_to_gcs_uri(state.selected_image_url)
        state.nb_mode = "generate"
        state.uploaded_image_gcs_uris = [gcs_uri]
        state.uploaded_image_display_urls = [
            create_display_url(gcs_uri),
        ]
        state.is_chained_followup = False
        state.chained_preview_url = ""

    if not state.image_size:
        state.image_size = (
            model_cfg.supported_image_sizes[0]
            if model_cfg and model_cfg.supported_image_sizes
            else "1K"
        )
    state.generated_image_urls = []
    state.generated_gcs_uris = []
    state.generated_image_captions = []
    state.generated_resolution = ""
    state.generated_svg_uri = ""
    state.generated_svg_layer_count = 0
    state.selected_image_url = ""
    state.generation_time = 0.0
    state.generation_complete = False
    state.thoughts = ""
    state.grounding_info = ""
    state.c2pa_manifests = {}
    # Keep state.previous_media_item_id (and active_interaction_id when stateful)
    # to maintain the chain.
    yield


def show_snackbar(state: PageState, message: str):
    """Displays a snackbar message at the bottom of the page."""
    state.snackbar_message = message
    state.show_snackbar = True
    yield
    time.sleep(3)
    state.show_snackbar = False
    yield
    # The snackbar will be hidden on the next interaction.


def _get_appended_prompt(base_prompt: str, num_images: int) -> str:
    """Appends the number of images prompt to the base prompt."""
    if num_images <= 1:
        return base_prompt

    suffix = f"Give me {num_images} images."

    if not base_prompt:
        return suffix

    # Avoid double punctuation
    if base_prompt.endswith((".", "!", "?")):
        return f"{base_prompt} {suffix}"
    return f"{base_prompt}. {suffix}"


def _generate_and_save(
    base_prompt: str,
    input_gcs_uris: list[str],
    *,
    use_chain: bool = True,
):
    """Core logic to generate or upscale images and save results to Firestore."""
    state = me.state(PageState)
    app_state = me.state(AppState)

    # Clear previous suggestions before generating new ones
    state.suggested_transformations = []

    model_cfg = get_gemini_image_model_config(state.selected_model)
    supports_interactions = bool(model_cfg and model_cfg.supports_interactions)
    supports_mask_edit = bool(model_cfg and model_cfg.supports_mask_edit)
    is_upscale = bool(supports_interactions and state.nb_mode == "upscale")
    is_svg_layering = bool(supports_interactions and state.nb_mode == "svg_layering")
    is_mask_edit = bool(
        supports_interactions and supports_mask_edit and state.nb_mode == "mask_edit",
    )
    mask_base_uri: str | None = None
    mask_gcs_uri: str | None = None
    mask_target_resolution: str | None = None

    if is_upscale:
        if not input_gcs_uris:
            yield from show_snackbar(
                state,
                "Please upload or select an image to upscale.",
            )
            return
        effective_image_size = (
            state.image_size
            if model_cfg and state.image_size in model_cfg.supported_upscale_sizes
            else "4K"
        )
        effective_aspect_ratio = ""
        effective_bg = "auto"
        effective_mime = state.output_mime_type or "image/png"
        final_prompt = ""
        effective_inputs = [input_gcs_uris[0]]
        prev_interaction_id = None
        should_store = False
        task = "upscale"
    elif is_svg_layering:
        if not (base_prompt or "").strip():
            yield from show_snackbar(
                state,
                "Please enter a prompt to generate a layered SVG.",
            )
            return
        effective_image_size = (
            state.image_size
            if state.image_size in NB3_SVG_LAYERING_SIZES
            else NB3_SVG_LAYERING_SIZES[0]
        )
        effective_aspect_ratio = state.aspect_ratio
        effective_bg = "auto"
        effective_mime = "image/png"
        final_prompt = base_prompt
        effective_inputs = list(input_gcs_uris)
        prev_interaction_id = None
        should_store = False
        task = "svg_layering"
    elif is_mask_edit:
        if not state.mask_base_image_gcs_uri:
            yield from show_snackbar(
                state,
                "Please upload or choose a Base Image to edit.",
            )
            return
        if not state.mask_has_strokes or not state.mask_data_url:
            yield from show_snackbar(
                state,
                "Please paint a mask region (or upload a binary PNG mask) first.",
            )
            return
        if not (base_prompt or "").strip():
            yield from show_snackbar(
                state,
                "Please enter a prompt describing the masked edit.",
            )
            return
        try:
            raw_mask_bytes = decode_mask_data_url(state.mask_data_url)
            target_dims = _parse_resolution_dims(state.mask_dimensions)
            mask_base_uri = state.mask_base_image_gcs_uri
            try:
                raw_base_bytes = download_from_gcs(state.mask_base_image_gcs_uri)
                opaque_base_bytes, base_dims, was_modified = (
                    ensure_opaque_base_image_png(raw_base_bytes)
                )
                target_dims = base_dims
                if was_modified:
                    analytics_logger.info(
                        f"Prepared mask base image (opaque RGB <= 2048px -> "
                        f"{base_dims[0]}x{base_dims[1]}) for NB3 binary mask editing.",
                    )
                    mask_base_uri = store_to_gcs(
                        folder="gemini_image_gen_masks",
                        file_name=f"base_opaque_{uuid.uuid4()}.png",
                        mime_type="image/png",
                        contents=opaque_base_bytes,
                    )
            except Exception as base_ex:
                analytics_logger.warning(
                    f"Could not inspect base image for NB3 mask preparation: {base_ex}",
                )
                if target_dims is None:
                    target_dims = _parse_resolution_dims(
                        get_image_resolution(state.mask_base_image_gcs_uri),
                    )
            normalized_mask_bytes, norm_mask_dims, white_pixels = (
                normalize_binary_mask_png(
                    raw_mask_bytes,
                    target_size=target_dims,
                )
            )
            mask_target_resolution = f"{norm_mask_dims[0]}x{norm_mask_dims[1]}"
        except Exception as ex:
            yield from show_snackbar(state, f"Invalid mask image: {ex}")
            return
        if white_pixels == 0:
            yield from show_snackbar(
                state,
                "The mask has no editable (white) pixels. Paint or invert the mask first.",
            )
            return

        mask_gcs_uri = store_to_gcs(
            folder="gemini_image_gen_masks",
            file_name=f"mask_{uuid.uuid4()}.png",
            mime_type="image/png",
            contents=normalized_mask_bytes,
        )
        effective_image_size = (
            state.image_size if state.image_size in NB3_MASK_EDIT_SIZES else ""
        )
        effective_aspect_ratio = ""
        effective_bg = "auto"
        effective_mime = state.output_mime_type or "image/png"
        final_prompt = base_prompt
        effective_inputs = list(input_gcs_uris)
        prev_interaction_id = None
        should_store = True
        task = None
    else:
        effective_image_size = state.image_size
        effective_aspect_ratio = state.aspect_ratio
        if (
            state.use_custom_dimensions
            and model_cfg is not None
            and model_cfg.supports_custom_dimensions
        ):
            dim_str = f"{state.custom_width}x{state.custom_height}"
            parsed_dims = parse_custom_dimensions(dim_str)
            if parsed_dims is None:
                yield from show_snackbar(
                    state,
                    f"Custom width and height must be between {MIN_CUSTOM_DIMENSION} and {MAX_CUSTOM_DIMENSION} px.",
                )
                return
            effective_image_size = f"{parsed_dims[0]}x{parsed_dims[1]}"
            effective_aspect_ratio = ""

        effective_bg = (
            state.background
            if (model_cfg is not None and model_cfg.supported_backgrounds)
            else "auto"
        )
        effective_mime = (
            "image/png"
            if effective_bg == "transparent"
            else (state.output_mime_type or "image/png")
        )
        final_prompt = _get_appended_prompt(base_prompt, state.num_images_to_generate)
        effective_inputs = list(input_gcs_uris)
        prev_interaction_id = (
            state.active_interaction_id
            if (
                use_chain
                and supports_interactions
                and state.is_chained_followup
                and state.active_interaction_id
            )
            else None
        )
        should_store = supports_interactions
        task = None

    persisted_sources = (
        [mask_base_uri, mask_gcs_uri, *effective_inputs]
        if is_mask_edit and mask_base_uri and mask_gcs_uri
        else effective_inputs
    )

    state.generated_svg_uri = ""
    state.generated_svg_layer_count = 0
    state.is_generating = True
    state.generation_complete = False
    yield

    start_time = time.time()
    original_resolution = (
        get_image_resolution(effective_inputs[0])
        if is_upscale and effective_inputs
        else (
            mask_target_resolution
            or state.mask_dimensions
            or get_image_resolution(mask_base_uri)
            if is_mask_edit and mask_base_uri
            else None
        )
    )
    item_mode = (
        "mask_edit"
        if is_mask_edit
        else (
            "svg_layering" if is_svg_layering else ("upscale" if is_upscale else None)
        )
    )
    item_comment = (
        "mask edited by nano banana 3"
        if is_mask_edit
        else (
            "layered SVG by nano banana 3"
            if is_svg_layering
            else (
                "upscaled by nano banana 3"
                if is_upscale
                else "generated by gemini image generation"
            )
        )
    )
    file_prefix = (
        "gemini_mask_edit"
        if is_mask_edit
        else (
            "gemini_svg"
            if is_svg_layering
            else ("gemini_upscale" if is_upscale else "gemini_image")
        )
    )
    meta: dict[str, object] = {}
    try:
        gcs_uris, execution_time, captions, grounding_info, all_thoughts = (
            generate_image_from_prompt_and_images(
                prompt=final_prompt,
                images=effective_inputs,
                aspect_ratio=effective_aspect_ratio,
                gcs_folder="gemini_image_generations",
                file_prefix=file_prefix,
                candidate_count=1,
                image_size=effective_image_size or None,
                use_search=False
                if (is_upscale or is_svg_layering or is_mask_edit)
                else state.use_search,
                use_image_search=False
                if (is_upscale or is_svg_layering or is_mask_edit)
                else state.use_image_search,
                thinking_level=None if is_upscale else state.thinking_level,
                include_thoughts=False if is_upscale else state.include_thoughts,
                model_name=state.selected_model,
                output_mime_type=effective_mime,
                metadata_out=meta,
                background=effective_bg,
                task=task,
                base_image=mask_base_uri,
                mask_image=mask_gcs_uri,
                previous_interaction_id=prev_interaction_id,
                store_interaction=should_store,
            )
        )

        state.generation_time = execution_time
        state.grounding_info = json.dumps(grounding_info) if grounding_info else ""
        state.thoughts = all_thoughts[0] if all_thoughts else ""
        new_interaction_id = str(meta.get("interaction_id") or "")
        svg_uris = meta.get("svg_uris") or []
        svg_layer_counts = meta.get("svg_layer_counts") or []
        primary_svg_uri = str(svg_uris[0]) if svg_uris else ""
        primary_svg_layers = (
            int(svg_layer_counts[0]) if svg_layer_counts else 0
        )

        if not gcs_uris and not primary_svg_uri:
            item = MediaItem(
                prompt=final_prompt,
                mime_type="image/svg+xml" if is_svg_layering else effective_mime,
                aspect=effective_aspect_ratio or effective_image_size or None,
                image_size=effective_image_size or None,
                original_resolution=original_resolution,
                mode=item_mode,
                background=effective_bg if effective_bg != "auto" else None,
                interaction_id=new_interaction_id or None,
                user_email=app_state.user_email,
                source_images_gcs=persisted_sources,
                comment=item_comment,
                model=state.selected_model,
                related_media_item_id=state.previous_media_item_id,
                error_message="No images returned.",
                generation_time=execution_time,
                grounding_info=state.grounding_info,
            )
            add_media_item_to_firestore(item)
            state.previous_media_item_id = item.id
            yield from show_snackbar(
                state,
                "No images were generated, but the attempt was logged to the library.",
            )
        else:
            state.generated_svg_uri = primary_svg_uri
            state.generated_svg_layer_count = primary_svg_layers
            state.generated_gcs_uris = gcs_uris
            state.generated_image_urls = [create_display_url(uri) for uri in gcs_uris]
            state.generated_image_captions = captions
            if is_mask_edit and gcs_uris:
                state.show_mask_editor_canvas = False

            if gcs_uris:
                resolutions = meta.get("resolutions") or []
                if resolutions and resolutions[0]:
                    state.generated_resolution = resolutions[0]
                else:
                    state.generated_resolution = get_image_resolution(gcs_uris[0])

                mime_types = meta.get("mime_types") or []
                primary_mime = (
                    mime_types[0] if mime_types and mime_types[0] else effective_mime
                )
                thumb_uris = meta.get("thumbnail_uris") or []
                primary_thumb = thumb_uris[0] if thumb_uris else None
                has_alpha_list = meta.get("has_alpha") or []
                primary_has_alpha = (
                    bool(has_alpha_list[0])
                    if has_alpha_list
                    else (effective_bg == "transparent")
                )
            else:
                state.generated_resolution = ""
                primary_mime = "image/svg+xml"
                primary_thumb = None
                primary_has_alpha = False
            state.generated_has_alpha = primary_has_alpha

            if is_upscale or is_svg_layering or not new_interaction_id:
                state.active_interaction_id = ""
                state.chain_turn_count = 0
            else:
                state.active_interaction_id = new_interaction_id
                state.chain_turn_count = (
                    state.chain_turn_count + 1 if prev_interaction_id else 1
                )
            state.is_chained_followup = False
            state.chained_preview_url = ""

            # Read C2PA Manifests for raster images
            state.c2pa_manifests = {}
            for i, uri in enumerate(gcs_uris):
                manifest = c2pa_service.read_manifest(uri)
                display_url = state.generated_image_urls[i]
                if manifest:
                    state.c2pa_manifests[display_url] = json.dumps(manifest)
                    if i == 0:
                        analytics_logger.info(
                            "C2PA manifest found and loaded for image 0.",
                        )

            state.selected_image_url = (
                state.generated_image_urls[0] if state.generated_image_urls else ""
            )

            item = MediaItem(
                gcs_uris=gcs_uris,
                thumbnail_uri=primary_thumb,
                captions=captions,
                prompt=final_prompt,
                mime_type=primary_mime,
                aspect=effective_aspect_ratio or effective_image_size or None,
                resolution=state.generated_resolution or None,
                original_resolution=original_resolution,
                image_size=effective_image_size or None,
                mode=item_mode,
                background=effective_bg if effective_bg != "auto" else None,
                has_alpha=primary_has_alpha,
                svg_uri=primary_svg_uri or None,
                svg_layer_count=primary_svg_layers if primary_svg_uri else None,
                interaction_id=new_interaction_id or None,
                user_email=app_state.user_email,
                source_images_gcs=persisted_sources,
                comment=item_comment,
                model=state.selected_model,
                related_media_item_id=state.previous_media_item_id,
                generation_time=execution_time,
                grounding_info=state.grounding_info,
            )
            add_media_item_to_firestore(item)
            state.previous_media_item_id = item.id
            yield from show_snackbar(state, "Automatically saved to library.")

    except Exception as ex:
        execution_time = time.time() - start_time
        analytics_logger.error(f"Failed to generate images. Details: {ex}")
        item = MediaItem(
            prompt=final_prompt,
            mime_type="image/svg+xml" if is_svg_layering else effective_mime,
            aspect=effective_aspect_ratio or effective_image_size or None,
            image_size=effective_image_size or None,
            original_resolution=original_resolution,
            mode=item_mode,
            background=effective_bg if effective_bg != "auto" else None,
            user_email=app_state.user_email,
            source_images_gcs=persisted_sources,
            comment=item_comment,
            model=state.selected_model,
            related_media_item_id=state.previous_media_item_id,
            error_message=str(ex),
            generation_time=execution_time,
        )
        add_media_item_to_firestore(item)
        state.previous_media_item_id = item.id
        yield from show_snackbar(state, f"An error occurred: {ex}")

    finally:
        state.is_generating = False
        state.generation_complete = True
        yield


def generate_images(e: me.ClickEvent):
    """Event handler for the main 'Generate Images' button."""
    state = me.state(PageState)
    yield from _generate_and_save(
        base_prompt=state.prompt,
        input_gcs_uris=state.uploaded_image_gcs_uris,
    )


def open_info_dialog(e: me.ClickEvent):
    """Open the info dialog."""
    state = me.state(PageState)
    state.info_dialog_open = True
    yield


def close_info_dialog(e: me.ClickEvent):
    """Close the info dialog."""
    state = me.state(PageState)
    state.info_dialog_open = False
    yield


from components.omni_button.omni_button import omni_button
from components.veo_button.veo_button import veo_button


def on_load(e: me.LoadEvent):
    """Handles the initial load of the page, checking for query parameters."""
    state = me.state(PageState)
    # This flag ensures the logic runs only once on initial page load,
    # not on subsequent yields or interactions.
    mode_param = me.query_params.get("mode")
    if mode_param in ("upscale", "svg_layering", "mask_edit"):
        model_cfg = get_gemini_image_model_config(state.selected_model)
        if model_cfg and model_cfg.supports_interactions:
            if mode_param != "mask_edit" or model_cfg.supports_mask_edit:
                state.nb_mode = mode_param
                state.use_custom_dimensions = False
                if (
                    mode_param == "upscale"
                    and state.image_size not in model_cfg.supported_upscale_sizes
                ):
                    state.image_size = "4K"
                elif (
                    mode_param == "svg_layering"
                    and state.image_size not in NB3_SVG_LAYERING_SIZES
                ):
                    state.image_size = NB3_SVG_LAYERING_SIZES[0]
                elif mode_param == "mask_edit":
                    if state.image_size not in NB3_MASK_EDIT_SIZES:
                        state.image_size = ""
                    state.show_mask_editor_canvas = True

    image_uri = me.query_params.get("image_uri")
    if image_uri:
        final_gcs_uri = image_uri
        # If a signed URL is passed, convert it back to a GCS URI.
        if image_uri.startswith("https://"):
            # Strip the query parameters from the signed URL.
            base_url = image_uri.split("?")[0]
            final_gcs_uri = https_url_to_gcs_uri(base_url)

        if state.nb_mode == "mask_edit" and final_gcs_uri:
            if not final_gcs_uri.split("?", 1)[0].lower().endswith(".svg"):
                state.mask_base_image_gcs_uri = final_gcs_uri
                state.mask_base_image_display_url = create_display_url(final_gcs_uri)
                _reset_mask_strokes(state)
                state.show_mask_editor_canvas = True
        elif final_gcs_uri and final_gcs_uri not in state.uploaded_image_gcs_uris:
            state.uploaded_image_gcs_uris.append(final_gcs_uri)
            state.uploaded_image_display_urls.append(
                create_display_url(final_gcs_uri),
            )
    yield


@me.page(
    path="/gemini_image_generation",
    title="Gemini Image Generation - GenMedia Creative Studio",
    on_load=on_load,
)
@me.page(
    path="/nano-banana",
    title="Gemini Image Generation - GenMedia Creative Studio",
    on_load=on_load,
)
def page():
    """Define the Mesop page route for Gemini Image Generation."""
    with page_scaffold(page_name="gemini_image_generation"):  # pylint: disable=E1129
        gemini_image_gen_page_content()
