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

"""Shared output gallery component for Gemini Image Generation pages."""

import json

import mesop as me

from common.utils import https_url_to_gcs_uri
from components.content_credentials.content_credentials import (
    content_credentials_viewer,
)
from components.download_button.download_button import download_button
from components.pill import pill
from components.search_entry_point.search_entry_point import search_entry_point
from components.styles import get_preview_backdrop_background
from components.svg_icon.svg_icon import svg_icon
from components.svg_layer_viewer.svg_layer_viewer import svg_layer_viewer


@me.stateclass
class _SvgLayerViewState:
    """Local toggle state for inspecting a generated layered SVG inline."""

    active_svg_uri: str = ""
    inspect_layers: bool = False


def _is_inspecting_svg(svg_uri: str) -> bool:
    """Return True when the user switched this SVG asset to Inspect Layers mode."""
    if not svg_uri or not svg_uri.startswith("gs://"):
        return False
    viewer_state = me.state(_SvgLayerViewState)
    return bool(viewer_state.inspect_layers and viewer_state.active_svg_uri == svg_uri)


def _on_svg_view_mode_change(e: me.ButtonToggleChangeEvent) -> None:
    """Switch between fast composite PNG preview and the sandboxed SVG Layer Viewer."""
    viewer_state = me.state(_SvgLayerViewState)
    viewer_state.active_svg_uri = e.key
    viewer_state.inspect_layers = e.value == "layers"


def _extract_grounding_links(info: dict) -> list[tuple[str, str]]:
    """Extract ``(title, uri)`` pairs from Vertex ``grounding_metadata`` JSON."""
    links: list[tuple[str, str]] = []
    # Current google-genai GroundingMetadata.model_dump() shape
    for chunk in info.get("grounding_chunks") or []:
        if isinstance(chunk, dict):
            web = chunk.get("web")
            if isinstance(web, dict) and web.get("uri"):
                links.append((web.get("title") or "Source", web["uri"]))
    # Legacy fallback shape
    if not links:
        for chunk in info.get("chunks") or []:
            if isinstance(chunk, dict) and chunk.get("uri"):
                links.append((chunk.get("title") or "Source", chunk["uri"]))
    return links


def render_grounding_info(grounding_info_str: str, theme_mode: str):
    """Renders the grounding information (search entry point and sources)."""
    if not grounding_info_str:
        return
    try:
        info = json.loads(grounding_info_str)
        if not info:
            return
        with me.expansion_panel(title="Search Sources", icon="travel_explore"):
            if (
                info.get("search_entry_point")
                and "rendered_content" in info["search_entry_point"]
            ):
                search_entry_point(
                    html_content=info["search_entry_point"]["rendered_content"],
                    theme_mode=theme_mode,
                )
            links = _extract_grounding_links(info)
            if links:
                me.text(
                    "Sources",
                    type="headline-6",
                    style=me.Style(margin=me.Margin(top=16, bottom=8)),
                )
                with me.box(
                    style=me.Style(display="flex", flex_direction="column", gap=4),
                ):
                    for title, uri in links:
                        with me.box(
                            style=me.Style(
                                display="flex",
                                flex_direction="row",
                                align_items="center",
                                gap=4,
                            ),
                        ):
                            me.icon(
                                "link",
                                style=me.Style(
                                    font_size=16,
                                    color=me.theme_var("primary"),
                                ),
                            )
                            me.link(
                                text=title,
                                url=uri,
                                style=me.Style(
                                    color=me.theme_var("primary"),
                                    text_decoration="none",
                                ),
                            )
    except Exception as e:
        me.text(f"Error parsing grounding info: {e}")
        me.text(grounding_info_str)


def _resolve_gcs_uri(state, index: int, display_url: str) -> str:
    """Resolve the GCS URI for a displayed output image."""
    gcs_uris = getattr(state, "generated_gcs_uris", None) or []
    if 0 <= index < len(gcs_uris) and gcs_uris[index]:
        return gcs_uris[index]
    return https_url_to_gcs_uri(display_url)


def _is_transparent_preview(state) -> bool:
    """Return True when the active generated image should render over a transparency backdrop."""
    return bool(
        getattr(state, "generated_has_alpha", False)
        or getattr(state, "background", "") == "transparent",
    )


def _preview_container_style(state, app_state) -> me.Style:
    """Build the style for the primary image preview wrapper."""
    if _is_transparent_preview(state):
        backdrop = getattr(state, "preview_backdrop", "checkerboard") or "checkerboard"
        return me.Style(
            position="relative",
            width="100%",
            display="flex",
            justify_content="center",
            border_radius=8,
            overflow="hidden",
            background=get_preview_backdrop_background(
                backdrop=backdrop,
                theme_mode=app_state.theme_mode,
            ),
            border=me.Border.all(
                me.BorderSide(
                    width=1,
                    style="solid",
                    color=me.theme_var("outline-variant"),
                ),
            ),
        )
    return me.Style(
        position="relative",
        width="100%",
        display="flex",
        justify_content="center",
    )


def _render_meta_bar(
    state,
    index: int,
    image_url: str,
    on_preview_backdrop_change=None,
):
    """Renders resolution/transparency/SVG pills, backdrop toggle, and download buttons."""
    gcs_uri = _resolve_gcs_uri(state, index, image_url)
    filename = gcs_uri.rsplit("/", 1)[-1] if gcs_uri else "generated_image.png"
    svg_uri = str(getattr(state, "generated_svg_uri", "") or "")
    svg_layer_count = int(getattr(state, "generated_svg_layer_count", 0) or 0)
    svg_filename = svg_uri.rsplit("/", 1)[-1] if svg_uri else "generated_layered.svg"
    is_transparent = _is_transparent_preview(state)
    with me.box(
        style=me.Style(
            display="flex",
            flex_direction="row",
            align_items="center",
            justify_content="space-between",
            flex_wrap="wrap",
            gap=12,
            margin=me.Margin(top=8),
        ),
    ):
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="row",
                align_items="center",
                flex_wrap="wrap",
                gap=8,
            ),
        ):
            if getattr(state, "generated_resolution", ""):
                pill(
                    label=f"Resolution: {state.generated_resolution}",
                    pill_type="resolution",
                )
            if is_transparent:
                pill(
                    label="Transparent PNG",
                    pill_type="transparent",
                )
            if svg_uri:
                svg_pill_label = (
                    f"Layered SVG · {svg_layer_count} layers"
                    if svg_layer_count > 0
                    else "Layered SVG"
                )
                pill(
                    label=svg_pill_label,
                    pill_type="svg",
                )
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="row",
                align_items="center",
                flex_wrap="wrap",
                gap=8,
            ),
        ):
            if svg_uri and svg_uri.startswith("gs://"):
                me.button_toggle(
                    key=svg_uri,
                    value="layers" if _is_inspecting_svg(svg_uri) else "preview",
                    buttons=[
                        me.ButtonToggleButton(label="Preview", value="preview"),
                        me.ButtonToggleButton(label="Inspect Layers", value="layers"),
                    ],
                    on_change=_on_svg_view_mode_change,
                    hide_selection_indicator=True,
                )
            if is_transparent and on_preview_backdrop_change is not None and not _is_inspecting_svg(svg_uri):
                me.button_toggle(
                    value=str(getattr(state, "preview_backdrop", "checkerboard")),
                    buttons=[
                        me.ButtonToggleButton(label="Checker", value="checkerboard"),
                        me.ButtonToggleButton(label="Light", value="light"),
                        me.ButtonToggleButton(label="Dark", value="dark"),
                    ],
                    on_change=on_preview_backdrop_change,
                    hide_selection_indicator=True,
                )
            if gcs_uri and gcs_uri.startswith("gs://"):
                download_button(
                    url=gcs_uri,
                    filename=filename,
                    label="Download PNG" if svg_uri else "",
                    key=f"download_{index}_{filename}",
                )
            if svg_uri and svg_uri.startswith("gs://"):
                download_button(
                    url=svg_uri,
                    filename=svg_filename,
                    label="Download SVG",
                    key=f"download_svg_{index}_{svg_filename}",
                )


def _svg_only_view(state, app_state):
    """Fallback view when task='svg_layering' returns an SVG without a raster preview."""
    svg_uri = str(getattr(state, "generated_svg_uri", "") or "")
    svg_layer_count = int(getattr(state, "generated_svg_layer_count", 0) or 0)
    svg_filename = svg_uri.rsplit("/", 1)[-1] if svg_uri else "generated_layered.svg"
    if svg_uri.startswith("gs://"):
        svg_layer_viewer(
            svg_uri=svg_uri,
            key=f"nb_svg_only_viewer_{svg_uri}",
        )
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="row",
                align_items="center",
                justify_content="space-between",
                flex_wrap="wrap",
                gap=12,
                margin=me.Margin(top=12),
                width="100%",
            ),
        ):
            pill(
                label=f"Layered SVG · {svg_layer_count} layers"
                if svg_layer_count > 0
                else "Layered SVG",
                pill_type="svg",
            )
            download_button(
                url=svg_uri,
                filename=svg_filename,
                label="Download SVG",
                key=f"download_svg_only_{svg_filename}",
            )
    else:
        with me.box(
            style=me.Style(
                width="100%",
                display="flex",
                flex_direction="column",
                align_items="center",
                justify_content="center",
                gap=16,
                padding=me.Padding.all(32),
                border_radius=12,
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
            me.icon(
                "layers",
                style=me.Style(
                    font_size=64,
                    color=me.theme_var("primary"),
                ),
            )
            me.text("Layered SVG Ready", type="headline-6")
            pill(
                label=f"Layered SVG · {svg_layer_count} layers"
                if svg_layer_count > 0
                else "Layered SVG",
                pill_type="svg",
            )
            me.text(
                "SVG files are served as sandboxed downloads for security. "
                "Download the vector file to inspect or edit layers in Illustrator, Figma, or Inkscape.",
                style=me.Style(
                    font_size=13,
                    color=me.theme_var("on-surface-variant"),
                    text_align="center",
                    max_width=460,
                ),
            )
    if getattr(state, "thoughts", None):
        with me.box(style=me.Style(margin=me.Margin(top=16), width="100%")):
            with me.expansion_panel(title="Thoughts", icon="psychology"):
                me.markdown(state.thoughts)
    if getattr(state, "grounding_info", None):
        with me.box(style=me.Style(margin=me.Margin(top=16), width="100%")):
            render_grounding_info(state.grounding_info, app_state.theme_mode)


@me.component
def gemini_image_gallery(
    state,
    app_state,
    on_thumbnail_click,
    custom_placeholder_icon: str = "banana",
    custom_evaluations_ui=None,
    on_preview_backdrop_change=None,
):
    """Shared right-column image gallery with C2PA, download, thoughts & grounding."""
    has_svg_output = bool(getattr(state, "generated_svg_uri", ""))
    if state.generation_complete and not state.generated_image_urls and not has_svg_output:
        me.text("No images returned.")
        return
    if not state.generated_image_urls and has_svg_output:
        with me.box(
            style=me.Style(
                width="100%",
                height="100%",
                display="flex",
                flex_direction="column",
                overflow_y="auto",
            ),
        ):
            _svg_only_view(state, app_state)
        return
    if not state.generated_image_urls:
        with me.box(
            style=me.Style(
                opacity=0.2,
                width=128,
                height=128,
                color=me.theme_var("on-surface-variant"),
            ),
        ):
            if (
                custom_placeholder_icon.endswith(".svg")
                or custom_placeholder_icon == "banana"
            ):
                svg_icon(icon_name=custom_placeholder_icon)
            else:
                me.icon(custom_placeholder_icon, style=me.Style(font_size=128))
        return
    with me.box(
        style=me.Style(
            width="100%",
            height="100%",
            display="flex",
            flex_direction="column",
            overflow_y="auto",
        ),
    ):
        if len(state.generated_image_urls) == 1:
            _single_image_view(
                state,
                app_state,
                custom_evaluations_ui,
                on_preview_backdrop_change,
            )
        else:
            _multi_image_view(
                state,
                app_state,
                on_thumbnail_click,
                custom_evaluations_ui,
                on_preview_backdrop_change,
            )


def _single_image_view(
    state,
    app_state,
    custom_evaluations_ui,
    on_preview_backdrop_change=None,
):
    image_url = state.generated_image_urls[0]
    captions = getattr(state, "generated_image_captions", None) or []
    caption = captions[0] if captions else ""
    svg_uri = str(getattr(state, "generated_svg_uri", "") or "")
    if _is_inspecting_svg(svg_uri):
        svg_layer_viewer(
            svg_uri=svg_uri,
            key=f"nb_svg_viewer_{svg_uri}",
        )
    else:
        with me.box(style=_preview_container_style(state, app_state)):
            me.image(
                src=image_url,
                alt=caption,
                style=me.Style(
                    width="100%",
                    max_height="85vh",
                    object_fit="contain",
                    border_radius=8,
                ),
            )
            with me.box(style=me.Style(position="absolute", top=16, right=16)):
                manifest_json = getattr(state, "c2pa_manifests", {}).get(image_url)
                if manifest_json:
                    content_credentials_viewer(manifest=manifest_json)
    _render_meta_bar(
        state,
        0,
        image_url,
        on_preview_backdrop_change=on_preview_backdrop_change,
    )
    if custom_evaluations_ui:
        custom_evaluations_ui(image_url)
    if getattr(state, "thoughts", None):
        with me.box(style=me.Style(margin=me.Margin(top=16), width="100%")):
            with me.expansion_panel(title="Thoughts", icon="psychology"):
                me.markdown(state.thoughts)
    if getattr(state, "grounding_info", None):
        with me.box(style=me.Style(margin=me.Margin(top=16), width="100%")):
            render_grounding_info(state.grounding_info, app_state.theme_mode)


def _multi_image_view(
    state,
    app_state,
    on_thumbnail_click,
    custom_evaluations_ui,
    on_preview_backdrop_change=None,
):
    with me.box(style=me.Style(display="flex", flex_direction="column", gap=16)):
        selected_index = (
            state.generated_image_urls.index(state.selected_image_url)
            if getattr(state, "selected_image_url", None) in state.generated_image_urls
            else 0
        )
        active_url = state.generated_image_urls[selected_index]
        captions = getattr(state, "generated_image_captions", None) or []
        caption = captions[selected_index] if selected_index < len(captions) else ""
        svg_uri = str(getattr(state, "generated_svg_uri", "") or "")
        if _is_inspecting_svg(svg_uri):
            svg_layer_viewer(
                svg_uri=svg_uri,
                key=f"nb_svg_viewer_multi_{svg_uri}",
            )
        else:
            with me.box(style=_preview_container_style(state, app_state)):
                me.image(
                    src=active_url,
                    alt=caption,
                    style=me.Style(
                        width="100%",
                        max_height="75vh",
                        object_fit="contain",
                        border_radius=8,
                    ),
                )
                with me.box(style=me.Style(position="absolute", top=16, right=16)):
                    manifest_json = getattr(state, "c2pa_manifests", {}).get(active_url)
                    if manifest_json:
                        content_credentials_viewer(manifest=manifest_json)
        _render_meta_bar(
            state,
            selected_index,
            active_url,
            on_preview_backdrop_change=on_preview_backdrop_change,
        )
        if custom_evaluations_ui:
            custom_evaluations_ui(active_url)
        thumb_bg = (
            get_preview_backdrop_background(
                backdrop=getattr(state, "preview_backdrop", "checkerboard")
                or "checkerboard",
                theme_mode=app_state.theme_mode,
            )
            if _is_transparent_preview(state)
            else None
        )
        with me.box(
            style=me.Style(
                display="flex",
                flex_direction="row",
                gap=16,
                justify_content="center",
            ),
        ):
            for i, url in enumerate(state.generated_image_urls):
                is_selected = url == active_url
                thumb_caption = captions[i] if i < len(captions) else ""
                with me.box(
                    key=url,
                    on_click=on_thumbnail_click,
                    style=me.Style(
                        padding=me.Padding.all(4),
                        border=me.Border.all(
                            me.BorderSide(
                                width=4,
                                style="solid",
                                color=me.theme_var("secondary")
                                if is_selected
                                else "transparent",
                            ),
                        ),
                        border_radius=12,
                        cursor="pointer",
                    ),
                ):
                    me.image(
                        src=url,
                        alt=thumb_caption,
                        style=me.Style(
                            width=100,
                            height=100,
                            object_fit="cover",
                            border_radius=6,
                            background=thumb_bg,
                        ),
                    )
        if getattr(state, "thoughts", None):
            with me.box(style=me.Style(margin=me.Margin(top=16), width="100%")):
                with me.expansion_panel(title="Thoughts", icon="psychology"):
                    me.markdown(state.thoughts)
        if getattr(state, "grounding_info", None):
            with me.box(style=me.Style(margin=me.Margin(top=16), width="100%")):
                render_grounding_info(state.grounding_info, app_state.theme_mode)
