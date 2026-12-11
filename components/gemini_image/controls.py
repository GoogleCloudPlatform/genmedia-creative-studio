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

"""Shared UI controls component for Gemini Image Generation pages."""

import mesop as me

from config.gemini_image_models import (
    GeminiImageModelConfig,
    MAX_CUSTOM_DIMENSION,
    MIN_CUSTOM_DIMENSION,
    NB3_MASK_EDIT_SIZES,
    NB3_SVG_LAYERING_SIZES,
)

_OUTPUT_MIME_LABELS = {
    "image/png": "PNG",
    "image/jpeg": "JPEG",
}

_BACKGROUND_LABELS = {
    "auto": "Auto",
    "opaque": "Opaque",
    "transparent": "Transparent",
}


@me.component
def gemini_image_controls(
    state,
    model_config: GeminiImageModelConfig | None,
    on_aspect_ratio_change,
    on_image_size_change,
    on_num_images_change,
    on_search_change,
    on_image_search_change,
    on_include_thoughts_change,
    on_thinking_level_change,
    on_use_custom_dimensions_change=None,
    on_custom_width_blur=None,
    on_custom_height_blur=None,
    on_output_mime_type_change=None,
    on_background_change=None,
    nb_mode: str = "generate",
):
    """Shared UI controls for Gemini Image Generation pages (/nano-banana & /banana-studio)."""
    supported_mimes = (
        getattr(model_config, "supported_output_mime_types", [])
        if model_config
        else []
    )

    if nb_mode == "upscale":
        upscale_sizes = (
            getattr(model_config, "supported_upscale_sizes", [])
            if model_config
            else []
        ) or ["2K", "4K", "8K"]
        current_size = (
            str(state.image_size)
            if str(state.image_size) in upscale_sizes
            else upscale_sizes[0]
        )
        show_upscale_mime = (
            on_output_mime_type_change is not None and len(supported_mimes) > 1
        )
        with me.box(
            style=me.Style(
                display="grid",
                grid_template_columns="minmax(0, 1fr) minmax(0, 1fr)"
                if show_upscale_mime
                else "minmax(0, 1fr)",
                gap=12,
                width="100%",
            ),
        ):
            me.select(
                label="Target Size",
                options=[
                    me.SelectOption(label=size, value=size) for size in upscale_sizes
                ],
                on_selection_change=on_image_size_change,
                value=current_size,
                style=me.Style(width="100%", min_width=0),
            )
            if show_upscale_mime:
                me.select(
                    label="Output Format",
                    options=[
                        me.SelectOption(
                            label=_OUTPUT_MIME_LABELS.get(mime, mime),
                            value=mime,
                        )
                        for mime in supported_mimes
                    ],
                    on_selection_change=on_output_mime_type_change,
                    value=str(getattr(state, "output_mime_type", "image/png")),
                    style=me.Style(width="100%", min_width=0),
                )
        if current_size == "8K":
            me.text(
                "8K outputs are saved to GCS; Library uses a lightweight preview thumbnail.",
                style=me.Style(
                    font_size=12,
                    color=me.theme_var("on-surface-variant"),
                    margin=me.Margin(top=4, bottom=8),
                ),
            )
        me.box(style=me.Style(height=12))
        return

    if nb_mode == "svg_layering":
        has_ar = bool(model_config and model_config.supported_aspect_ratios)
        svg_sizes = list(NB3_SVG_LAYERING_SIZES)
        current_svg_size = (
            str(state.image_size)
            if str(state.image_size) in svg_sizes
            else svg_sizes[0]
        )
        with me.box(
            style=me.Style(
                display="grid",
                grid_template_columns="minmax(0, 1fr) minmax(0, 1fr)"
                if has_ar
                else "minmax(0, 1fr)",
                gap=12,
                width="100%",
            ),
        ):
            if has_ar:
                me.select(
                    label="Aspect Ratio",
                    options=[
                        me.SelectOption(label=ar, value=ar)
                        for ar in model_config.supported_aspect_ratios
                    ],
                    on_selection_change=on_aspect_ratio_change,
                    value=str(state.aspect_ratio),
                    style=me.Style(width="100%", min_width=0),
                )
            me.select(
                label="Preview Size",
                options=[
                    me.SelectOption(label=size, value=size) for size in svg_sizes
                ],
                on_selection_change=on_image_size_change,
                value=current_svg_size,
                style=me.Style(width="100%", min_width=0),
            )
        me.text(
            "Generates an editable layered .svg plus a composite .png preview. "
            "High thinking is recommended for clean layers.",
            style=me.Style(
                font_size=12,
                color=me.theme_var("on-surface-variant"),
                margin=me.Margin(top=6, bottom=12),
            ),
        )
        if model_config and getattr(model_config, "supports_thinking", False):
            thinking_levels = getattr(
                model_config,
                "supported_thinking_levels",
                ["MINIMAL", "HIGH"],
            )
            with me.box(
                style=me.Style(
                    display="grid",
                    grid_template_columns="auto minmax(0, 1fr)",
                    gap=12,
                    align_items="center",
                    width="100%",
                    margin=me.Margin(bottom=16),
                ),
            ):
                me.checkbox(
                    label="Show Thoughts",
                    checked=state.include_thoughts,
                    on_change=on_include_thoughts_change,
                )
                me.select(
                    label="Thinking Level",
                    options=[
                        me.SelectOption(label=level.title(), value=level)
                        for level in thinking_levels
                    ],
                    on_selection_change=on_thinking_level_change,
                    value=str(state.thinking_level),
                    style=me.Style(width="100%", min_width=0),
                )
        return

    if nb_mode == "mask_edit":
        mask_sizes = list(NB3_MASK_EDIT_SIZES)
        current_mask_size = (
            str(state.image_size)
            if str(state.image_size) in mask_sizes
            else ""
        )
        show_mask_mime = (
            on_output_mime_type_change is not None and len(supported_mimes) > 1
        )
        with me.box(
            style=me.Style(
                display="grid",
                grid_template_columns="minmax(0, 1fr) minmax(0, 1fr)"
                if show_mask_mime
                else "minmax(0, 1fr)",
                gap=12,
                width="100%",
            ),
        ):
            me.select(
                label="Output Size",
                options=[
                    me.SelectOption(
                        label="Auto (Base)" if size == "" else size,
                        value=size,
                    )
                    for size in mask_sizes
                ],
                on_selection_change=on_image_size_change,
                value=current_mask_size,
                style=me.Style(width="100%", min_width=0),
            )
            if show_mask_mime:
                me.select(
                    label="Output Format",
                    options=[
                        me.SelectOption(
                            label=_OUTPUT_MIME_LABELS.get(mime, mime),
                            value=mime,
                        )
                        for mime in supported_mimes
                    ],
                    on_selection_change=on_output_mime_type_change,
                    value=str(getattr(state, "output_mime_type", "image/png")),
                    style=me.Style(width="100%", min_width=0),
                )
        me.text(
            "Preserves base image geometry. Paint the editable region in the canvas on the right.",
            style=me.Style(
                font_size=12,
                color=me.theme_var("on-surface-variant"),
                margin=me.Margin(top=6, bottom=12),
            ),
        )
        if model_config and getattr(model_config, "supports_thinking", False):
            thinking_levels = getattr(
                model_config,
                "supported_thinking_levels",
                ["MINIMAL", "HIGH"],
            )
            with me.box(
                style=me.Style(
                    display="grid",
                    grid_template_columns="auto minmax(0, 1fr)",
                    gap=12,
                    align_items="center",
                    width="100%",
                    margin=me.Margin(bottom=16),
                ),
            ):
                me.checkbox(
                    label="Show Thoughts",
                    checked=state.include_thoughts,
                    on_change=on_include_thoughts_change,
                )
                me.select(
                    label="Thinking Level",
                    options=[
                        me.SelectOption(label=level.title(), value=level)
                        for level in thinking_levels
                    ],
                    on_selection_change=on_thinking_level_change,
                    value=str(state.thinking_level),
                    style=me.Style(width="100%", min_width=0),
                )
        return

    supports_custom = bool(
        model_config
        and getattr(model_config, "supports_custom_dimensions", False)
        and on_use_custom_dimensions_change is not None
    )
    use_custom = supports_custom and bool(
        getattr(state, "use_custom_dimensions", False),
    )

    if supports_custom:
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="row",
                align_items="center",
                justify_content="space-between",
                margin=me.Margin(bottom=8),
            ),
        ):
            me.checkbox(
                label="Custom Dimensions (W×H)",
                checked=use_custom,
                on_change=on_use_custom_dimensions_change,
            )

    if use_custom:
        with me.box(
            style=me.Style(
                display="grid",
                grid_template_columns="minmax(0, 1fr) minmax(0, 1fr)",
                gap=12,
                width="100%",
            ),
        ):
            me.input(
                label=f"Width ({MIN_CUSTOM_DIMENSION}–{MAX_CUSTOM_DIMENSION})",
                value=str(getattr(state, "custom_width", "1536")),
                on_blur=on_custom_width_blur,
                type="number",
                style=me.Style(width="100%", min_width=0),
            )
            me.input(
                label=f"Height ({MIN_CUSTOM_DIMENSION}–{MAX_CUSTOM_DIMENSION})",
                value=str(getattr(state, "custom_height", "768")),
                on_blur=on_custom_height_blur,
                type="number",
                style=me.Style(width="100%", min_width=0),
            )
        me.text(
            "Custom dimensions override preset Aspect Ratio.",
            style=me.Style(
                font_size=12,
                color=me.theme_var("on-surface-variant"),
                margin=me.Margin(bottom=12),
            ),
        )
    else:
        has_ar = bool(model_config and model_config.supported_aspect_ratios)
        has_size = bool(model_config and model_config.supported_image_sizes)
        if has_ar or has_size:
            with me.box(
                style=me.Style(
                    display="grid",
                    grid_template_columns="minmax(0, 1fr) minmax(0, 1fr)"
                    if (has_ar and has_size)
                    else "minmax(0, 1fr)",
                    gap=12,
                    width="100%",
                ),
            ):
                if has_ar:
                    me.select(
                        label="Aspect Ratio",
                        options=[
                            me.SelectOption(label=ar, value=ar)
                            for ar in model_config.supported_aspect_ratios
                        ],
                        on_selection_change=on_aspect_ratio_change,
                        value=str(state.aspect_ratio),
                        style=me.Style(width="100%", min_width=0),
                    )

                if has_size:
                    me.select(
                        label="Image Size",
                        options=[
                            me.SelectOption(label=size, value=size)
                            for size in model_config.supported_image_sizes
                        ],
                        on_selection_change=on_image_size_change,
                        value=str(state.image_size),
                        style=me.Style(width="100%", min_width=0),
                    )

        if str(state.image_size) == "8K":
            me.text(
                "8K outputs are saved to GCS; Library uses a lightweight preview thumbnail.",
                style=me.Style(
                    font_size=12,
                    color=me.theme_var("on-surface-variant"),
                    margin=me.Margin(top=4, bottom=8),
                ),
            )

    supported_backgrounds = (
        getattr(model_config, "supported_backgrounds", []) if model_config else []
    )
    show_mime = on_output_mime_type_change is not None and len(supported_mimes) > 1
    show_bg = on_background_change is not None and len(supported_backgrounds) > 1
    current_bg = str(getattr(state, "background", "auto"))
    is_transparent = show_bg and current_bg == "transparent"

    if show_mime or show_bg:
        with me.box(
            style=me.Style(
                display="grid",
                grid_template_columns="minmax(0, 1fr) minmax(0, 1fr)"
                if (show_bg and show_mime)
                else "minmax(0, 1fr)",
                gap=12,
                width="100%",
                margin=me.Margin(top=12),
            ),
        ):
            if show_bg:
                me.select(
                    label="Background",
                    options=[
                        me.SelectOption(
                            label=_BACKGROUND_LABELS.get(bg, bg.title()),
                            value=bg,
                        )
                        for bg in supported_backgrounds
                    ],
                    on_selection_change=on_background_change,
                    value=current_bg,
                    style=me.Style(width="100%", min_width=0),
                )
            if show_mime:
                me.select(
                    label="Output Format",
                    options=[
                        me.SelectOption(
                            label=_OUTPUT_MIME_LABELS.get(mime, mime),
                            value=mime,
                        )
                        for mime in supported_mimes
                    ],
                    on_selection_change=on_output_mime_type_change,
                    value="image/png"
                    if is_transparent
                    else str(getattr(state, "output_mime_type", "image/png")),
                    disabled=is_transparent,
                    style=me.Style(width="100%", min_width=0),
                )
        if is_transparent:
            me.text(
                "Transparent background requires PNG (RGBA).",
                style=me.Style(
                    font_size=12,
                    color=me.theme_var("on-surface-variant"),
                    margin=me.Margin(top=4),
                ),
            )

    me.box(style=me.Style(height=12))

    max_output_images = model_config.max_output_images if model_config else 1
    if max_output_images > 1:
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="row",
                gap=16,
                align_items="center",
                margin=me.Margin(bottom=12),
            ),
        ):
            me.select(
                label="Number of Images",
                options=[me.SelectOption(label="Auto", value="0")]
                + [
                    me.SelectOption(label=str(i), value=str(i))
                    for i in range(1, max_output_images + 1)
                ],
                on_selection_change=on_num_images_change,
                value=str(state.num_images_to_generate),
                style=me.Style(flex_grow=1),
            )

    if model_config and model_config.supports_search:
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="row",
                flex_wrap="wrap",
                gap=12,
                align_items="center",
                margin=me.Margin(bottom=12),
            ),
        ):
            me.checkbox(
                label="Web Search",
                checked=state.use_search,
                on_change=on_search_change,
            )
            me.checkbox(
                label="Image Search",
                checked=state.use_image_search,
                on_change=on_image_search_change,
            )

    if model_config and getattr(model_config, "supports_thinking", False):
        thinking_levels = getattr(
            model_config,
            "supported_thinking_levels",
            ["MINIMAL", "HIGH"],
        )
        with me.box(
            style=me.Style(
                display="grid",
                grid_template_columns="auto minmax(0, 1fr)",
                gap=12,
                align_items="center",
                width="100%",
                margin=me.Margin(bottom=16),
            ),
        ):
            me.checkbox(
                label="Show Thoughts",
                checked=state.include_thoughts,
                on_change=on_include_thoughts_change,
            )
            me.select(
                label="Thinking Level",
                options=[
                    me.SelectOption(label=level.title(), value=level)
                    for level in thinking_levels
                ],
                on_selection_change=on_thinking_level_change,
                value=str(state.thinking_level),
                style=me.Style(width="100%", min_width=0),
            )
