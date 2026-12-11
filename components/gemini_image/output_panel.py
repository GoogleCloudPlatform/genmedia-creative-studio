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

"""Right-column canvas/gallery output panel and info dialog for /nano-banana."""

from collections.abc import Callable

import mesop as me

from components.dialog import dialog
from components.gemini_image.gallery import gemini_image_gallery
from components.gemini_image.state_helpers import CHIP_STYLE
from components.mask_editor.mask_editor import mask_editor
from state.gemini_image_generation_state import PageState
from state.state import AppState


def nano_banana_info_dialog(
    *,
    is_open: bool,
    info_data: dict | None,
    model_name: str,
    on_close: Callable[[me.ClickEvent], object],
) -> None:
    """Render the About Gemini Image Generation modal dialog when open."""
    if not is_open or not info_data:
        return
    with dialog(is_open=is_open):  # pylint: disable=not-context-manager
        me.text(f"About {info_data['title']}", type="headline-6")
        me.markdown(info_data["description"])
        me.divider()
        me.text("Current Settings", type="headline-6")
        me.text(f"Model: {model_name}")
        with me.box(style=me.Style(margin=me.Margin(top=16))):
            me.button("Close", on_click=on_close, type="flat")


def gemini_image_output_panel(
    state: PageState,
    app_state: AppState,
    *,
    is_mask_edit_mode: bool,
    on_thumbnail_click: Callable[[me.ClickEvent], object],
    on_preview_backdrop_change: Callable[[me.ButtonToggleChangeEvent], object],
    on_mask_change: Callable[[me.WebEvent], object],
    on_view_mask_result_click: Callable[[me.ClickEvent], object],
    on_toggle_mask_canvas_click: Callable[[me.ClickEvent], object],
    on_mask_edit_selected_click: Callable[[me.ClickEvent], object],
) -> None:
    """Render the right-hand workspace: interactive mask canvas or generated gallery."""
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
                state.show_mask_editor_canvas or not state.generated_image_urls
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
                        me.text("Mask Editor Canvas", type="headline-6")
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
