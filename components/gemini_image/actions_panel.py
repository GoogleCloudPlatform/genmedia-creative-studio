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

"""Post-generation Actions row, image presets, and transformation chips for /nano-banana."""

import json
from collections.abc import Callable

import mesop as me

from common.utils import https_url_to_gcs_uri
from components.gemini_image.state_helpers import CHIP_STYLE, get_all_image_presets
from components.omni_button.omni_button import omni_button
from components.styles import get_checkerboard_background
from components.svg_icon.svg_icon import svg_icon
from components.veo_button.veo_button import veo_button
from state.gemini_image_generation_state import PageState
from state.state import AppState


def selected_image_actions_row(
    state: PageState,
    app_state: AppState,
    *,
    supports_interactions: bool,
    supports_mask_edit: bool,
    is_mask_edit_mode: bool,
    on_continue_click: Callable[[me.ClickEvent], object],
    on_upscale_selected_click: Callable[[me.ClickEvent], object],
    on_mask_edit_selected_click: Callable[[me.ClickEvent], object],
    supports_svg_layering: bool = False,
    on_svg_layering_selected_click: Callable[[me.ClickEvent], object] | None = None,
) -> None:
    """Render downstream raster Actions (Continue, Upscale, Mask Edit, Omni, Veo)."""
    if (
        not state.generated_image_urls
        or not state.selected_image_url
        or state.selected_image_url.split("?", 1)[0].lower().endswith(".svg")
    ):
        return

    is_transparent_result = bool(
        state.generated_has_alpha or state.background == "transparent",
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
                        "Mask Output" if is_mask_edit_mode else "Mask Edit",
                        on_click=on_mask_edit_selected_click,
                        type="stroked",
                    )
                if supports_svg_layering and on_svg_layering_selected_click is not None:
                    me.button(
                        "Layered SVG",
                        on_click=on_svg_layering_selected_click,
                        type="stroked",
                    )
            # Stack the video actions so the row fits the narrow left panel.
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


def image_presets_panel(
    state: PageState,
    *,
    is_upscale_mode: bool,
    is_svg_mode: bool,
    is_mask_edit_mode: bool,
    on_image_action_click: Callable[[me.ClickEvent], object],
    on_suggest_transformations_click: Callable[[me.ClickEvent], object],
    on_transformation_click: Callable[[me.ClickEvent], object],
) -> None:
    """Render categorized image action presets and AI-suggested transformations."""
    if (
        not is_upscale_mode
        and not is_svg_mode
        and not is_mask_edit_mode
        and (state.generated_image_urls or state.uploaded_image_gcs_uris)
    ):
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="column",
                gap=8,
                margin=me.Margin(top=16),
            ),
        ):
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
                        gap=8,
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
                    style=CHIP_STYLE,
                )

    if (
        not is_upscale_mode
        and not is_svg_mode
        and not is_mask_edit_mode
        and state.suggested_transformations
    ):
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="row",
                gap=16,
                margin=me.Margin(top=16),
            ),
        ):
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
