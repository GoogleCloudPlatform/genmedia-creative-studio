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

"""Left-sidebar input UI components for the Gemini Image Generation workspace."""

from collections.abc import Callable

import mesop as me

from components.banana_button.banana_button import banana_button
from components.gemini_image.state_helpers import CHIP_STYLE
from components.image_thumbnail import image_thumbnail
from components.library.events import LibrarySelectionChangeEvent
from components.library.library_chooser_button import library_chooser_button
from components.pill import pill
from components.styles import get_checkerboard_background
from config.gemini_image_models import GEMINI_IMAGE_MODELS, GeminiImageModelConfig
from state.gemini_image_generation_state import PageState
from state.state import AppState


def model_selector_row(
    state: PageState,
    on_model_select: Callable[[me.WebEvent], object],
) -> None:
    """Render the Nano Banana model selector buttons."""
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


def nb_mode_toggle_row(
    *,
    supports_interactions: bool,
    supports_mask_edit: bool,
    supported_tasks: list[str],
    effective_nb_mode: str,
    on_nb_mode_change: Callable[[me.ButtonToggleChangeEvent], object],
) -> None:
    """Render the Generate / Upscale / Layered SVG / Mask Edit toggle for NB3."""
    if not supports_interactions:
        return
    mode_buttons = [
        me.ButtonToggleButton(
            label="Generate" if supports_mask_edit else "Generate / Edit",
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


def chained_session_banner(
    state: PageState,
    app_state: AppState,
    *,
    is_upscale_mode: bool,
    is_svg_mode: bool,
    is_mask_edit_mode: bool,
    on_unchain_click: Callable[[me.ClickEvent], object],
) -> None:
    """Render the active stateful Interactions API Chained Session banner."""
    if (
        is_upscale_mode
        or is_svg_mode
        or is_mask_edit_mode
        or not state.is_chained_followup
        or not state.active_interaction_id
    ):
        return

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


def mode_instruction_text(
    state: PageState,
    *,
    is_upscale_mode: bool,
    is_svg_mode: bool,
    is_mask_edit_mode: bool,
) -> str:
    """Return contextual helper instructions for the active Nano Banana mode."""
    if is_upscale_mode:
        return "Upload or choose an image to upscale natively (2K, 4K, or 8K)"
    if is_svg_mode:
        if state.uploaded_image_gcs_uris:
            return "Describe how to turn the loaded image into an editable layered SVG (+ PNG preview)"
        return "Describe an illustration, logo, or poster to generate an editable layered SVG (+ PNG preview)"
    if is_mask_edit_mode:
        return "Select a base image, paint the region to edit on the right, and describe your edit"
    if state.is_chained_followup and state.active_interaction_id:
        return "Describe your next edit (optionally add extra reference media)"
    return "Type a prompt or add images and a prompt"


def media_upload_section(
    state: PageState,
    model_config: GeminiImageModelConfig | None,
    *,
    is_upscale_mode: bool,
    is_mask_edit_mode: bool,
    on_upload: Callable[[me.UploadEvent], object],
    on_library_select: Callable[[LibrarySelectionChangeEvent], object],
    on_remove_image: Callable[[me.ClickEvent], object],
    on_mask_base_upload: Callable[[me.UploadEvent], object],
    on_mask_base_library_select: Callable[[LibrarySelectionChangeEvent], object],
    on_remove_mask_base: Callable[[me.ClickEvent], object],
) -> None:
    """Render either the Mask Edit base+reference uploaders or standard media uploaders."""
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
        model_config.supported_input_mime_types if model_config else default_mimes
    )
    image_only_mimes = [m for m in accepted_mimes if m.startswith("image/")] or [
        "image/png",
        "image/jpeg",
        "image/webp",
    ]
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
                        mask_label = f"Mask ready · {state.mask_coverage_pct:.1f}%"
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
                        for i, uri in enumerate(state.uploaded_image_display_urls):
                            image_thumbnail(
                                image_uri=uri,
                                index=i,
                                on_remove=on_remove_image,
                                icon_size=18,
                            )
        return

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


def generation_cta_row(
    state: PageState,
    *,
    is_upscale_mode: bool,
    is_svg_mode: bool,
    is_mask_edit_mode: bool,
    on_generate: Callable[[me.ClickEvent], object],
    on_clear: Callable[[me.ClickEvent], object],
) -> None:
    """Render the primary Generate/Upscale/SVG/Mask CTA button, Clear icon, and timer."""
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
            cta_disabled = (is_upscale_mode and not state.uploaded_image_gcs_uris) or (
                is_mask_edit_mode
                and (not state.mask_base_image_gcs_uri or not state.mask_has_strokes)
            )
            me.button(
                cta_label,
                on_click=on_generate,
                type="raised",
                disabled=cta_disabled,
            )
            with me.content_button(on_click=on_clear, type="icon"):
                me.icon("delete_sweep")

        if state.generation_complete and state.generation_time > 0:
            me.text(
                f"{state.generation_time:.2f} seconds",
                style=me.Style(font_size=12),
            )
