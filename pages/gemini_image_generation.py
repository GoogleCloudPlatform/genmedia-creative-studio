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

import mesop as me

from components.gemini_image.actions_panel import (
    image_presets_panel,
    selected_image_actions_row,
)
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
from components.gemini_image.generation import (
    generate_and_save as _generate_and_save,  # noqa: F401
)
from components.gemini_image.input_panel import (
    chained_session_banner,
    generation_cta_row,
    media_upload_section,
    mode_instruction_text,
    model_selector_row,
    nb_mode_toggle_row,
)
from components.gemini_image.output_panel import (
    gemini_image_output_panel,
    nano_banana_info_dialog,
)
from components.gemini_image.page_handlers import (
    close_info_dialog,
    generate_images,
    on_clear_click,
    on_continue_click,
    on_image_action_click,
    on_library_select,
    on_load,
    on_mask_base_library_select,
    on_mask_base_upload,
    on_mask_change,
    on_mask_edit_selected_click,
    on_remove_image,
    on_remove_mask_base,
    on_suggest_transformations_click,
    on_svg_layering_selected_click,
    on_toggle_mask_canvas_click,
    on_transformation_click,
    on_unchain_click,
    on_upload,
    on_upscale_selected_click,
    on_view_mask_result_click,
    open_info_dialog,
)
from components.gemini_image.state_helpers import (
    CHIP_STYLE,  # noqa: F401
    NANO_BANANA_INFO,
    get_all_image_presets,  # noqa: F401
    show_snackbar,  # noqa: F401
)
from components.header import header
from components.page_scaffold import page_frame, page_scaffold
from components.snackbar import snackbar
from config.gemini_image_models import get_gemini_image_model_config
from state.gemini_image_generation_state import PageState
from state.state import AppState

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


def gemini_image_gen_page_content():
    """Render the main UI for the Gemini Image Generation (/nano-banana) page."""
    state = me.state(PageState)
    app_state = me.state(AppState)
    current_model_name = state.selected_model
    model_config = get_gemini_image_model_config(current_model_name)

    nano_banana_info_dialog(
        is_open=state.info_dialog_open,
        info_data=NANO_BANANA_INFO,
        model_name=model_config.model_name if model_config else current_model_name,
        on_close=close_info_dialog,
    )

    supports_interactions = bool(model_config and model_config.supports_interactions)
    supports_mask_edit = bool(model_config and model_config.supports_mask_edit)
    supported_tasks = (
        list(model_config.supported_tasks)
        if model_config and model_config.supported_tasks
        else []
    )
    effective_nb_mode = state.nb_mode if supports_interactions else "generate"
    if effective_nb_mode == "mask_edit" and not supports_mask_edit:
        effective_nb_mode = "generate"
    is_upscale_mode = effective_nb_mode == "upscale"
    is_svg_mode = effective_nb_mode == "svg_layering"
    is_mask_edit_mode = effective_nb_mode == "mask_edit"

    with page_frame():  # pylint: disable=E1129
        header(
            "Gemini Image Generation",
            "spark",
            show_info_button=True,
            on_info_click=open_info_dialog,
        )

        with me.box(style=me.Style(display="flex", flex_direction="row", gap=16)):
            # Left column: model selector, mode toggle, inputs, controls, CTA, actions, presets
            with me.box(
                style=me.Style(
                    width=400,
                    background=me.theme_var("surface-container-lowest"),
                    padding=me.Padding.all(16),
                    border_radius=12,
                ),
            ):
                model_selector_row(state=state, on_model_select=on_model_select)
                nb_mode_toggle_row(
                    supports_interactions=supports_interactions,
                    supports_mask_edit=supports_mask_edit,
                    supported_tasks=supported_tasks,
                    effective_nb_mode=effective_nb_mode,
                    on_nb_mode_change=on_nb_mode_change,
                )
                chained_session_banner(
                    state=state,
                    app_state=app_state,
                    is_upscale_mode=is_upscale_mode,
                    is_svg_mode=is_svg_mode,
                    is_mask_edit_mode=is_mask_edit_mode,
                    on_unchain_click=on_unchain_click,
                )

                me.text(
                    mode_instruction_text(
                        state=state,
                        is_upscale_mode=is_upscale_mode,
                        is_svg_mode=is_svg_mode,
                        is_mask_edit_mode=is_mask_edit_mode,
                    ),
                    style=me.Style(margin=me.Margin(bottom=16)),
                )

                media_upload_section(
                    state=state,
                    model_config=model_config,
                    is_upscale_mode=is_upscale_mode,
                    is_mask_edit_mode=is_mask_edit_mode,
                    on_upload=on_upload,
                    on_library_select=on_library_select,
                    on_remove_image=on_remove_image,
                    on_mask_base_upload=on_mask_base_upload,
                    on_mask_base_library_select=on_mask_base_library_select,
                    on_remove_mask_base=on_remove_mask_base,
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

                generation_cta_row(
                    state=state,
                    is_upscale_mode=is_upscale_mode,
                    is_svg_mode=is_svg_mode,
                    is_mask_edit_mode=is_mask_edit_mode,
                    on_generate=generate_images,
                    on_clear=on_clear_click,
                )

                selected_image_actions_row(
                    state=state,
                    app_state=app_state,
                    supports_interactions=supports_interactions,
                    supports_mask_edit=supports_mask_edit,
                    is_mask_edit_mode=is_mask_edit_mode,
                    on_continue_click=on_continue_click,
                    on_upscale_selected_click=on_upscale_selected_click,
                    on_mask_edit_selected_click=on_mask_edit_selected_click,
                    supports_svg_layering="svg_layering" in supported_tasks,
                    on_svg_layering_selected_click=on_svg_layering_selected_click,
                )

                image_presets_panel(
                    state=state,
                    is_upscale_mode=is_upscale_mode,
                    is_svg_mode=is_svg_mode,
                    is_mask_edit_mode=is_mask_edit_mode,
                    on_image_action_click=on_image_action_click,
                    on_suggest_transformations_click=on_suggest_transformations_click,
                    on_transformation_click=on_transformation_click,
                )

            # Right column: interactive mask canvas or generated image gallery
            gemini_image_output_panel(
                state=state,
                app_state=app_state,
                is_mask_edit_mode=is_mask_edit_mode,
                on_thumbnail_click=on_thumbnail_click,
                on_preview_backdrop_change=on_preview_backdrop_change,
                on_mask_change=on_mask_change,
                on_view_mask_result_click=on_view_mask_result_click,
                on_toggle_mask_canvas_click=on_toggle_mask_canvas_click,
                on_mask_edit_selected_click=on_mask_edit_selected_click,
            )

        snackbar(is_visible=state.show_snackbar, label=state.snackbar_message)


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
