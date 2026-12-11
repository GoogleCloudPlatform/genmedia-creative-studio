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

# pyright: basic

"""A component for displaying media item details, including a carousel."""

import os
from collections.abc import Callable

import mesop as me

from common.metadata import MediaItem
from common.utils import create_display_url
from components.download_button.download_button import download_button
from components.edit_button.edit_button import edit_button
from components.pill import pill
from components.styles import get_checkerboard_background
from components.svg_layer_viewer.svg_layer_viewer import svg_layer_viewer


@me.stateclass
class CarouselState:
    """State for the image carousel."""

    current_index: int = 0
    current_index_gcsuri: str
    inspect_svg_uri: str = ""
    inspect_svg_layers: bool = False


def on_svg_inspect_toggle(e: me.ButtonToggleChangeEvent) -> None:
    """Toggle between raster preview and interactive SVG Layer Viewer in Library v1."""
    state = me.state(CarouselState)
    state.inspect_svg_uri = e.key
    state.inspect_svg_layers = e.value == "layers"


def on_next(e: me.ClickEvent) -> None:
    """Event handler for the 'Next' button in the image carousel.

    Args:
        e: The Mesop click event.

    """
    state = me.state(CarouselState)
    state.current_index += 1


def on_prev(e: me.ClickEvent) -> None:
    """Event handler for the 'Previous' button in the image carousel.

    Args:
        e: The Mesop click event.

    """
    state = me.state(CarouselState)
    state.current_index -= 1


from components.omni_button.omni_button import omni_button
from components.veo_button.veo_button import veo_button


@me.component
def image_details(item: MediaItem, on_click_permalink: Callable) -> None:
    """A component that displays image details in a carousel.

    Args:
        item: The MediaItem to display.

    """
    state = me.state(CarouselState)

    raster_uris = [
        uri
        for uri in (item.gcs_uris or [])
        if not uri.split("?", 1)[0].lower().endswith(".svg")
    ]
    svg_uri = item.svg_uri or next(
        (
            uri
            for uri in (item.gcs_uris or [])
            if uri.split("?", 1)[0].lower().endswith(".svg")
        ),
        None,
    )

    # Handle case where there are no raster or SVG assets to display.
    if not raster_uris and not svg_uri:
        me.text("Image data not available for this item.")
        return

    num_images = len(raster_uris)

    # Defensively reset index if it's out of bounds. This can happen if the
    # component is re-rendered with a new item that has fewer images.
    if num_images and state.current_index >= num_images:
        state.current_index = 0

    image_url = (
        create_display_url(raster_uris[state.current_index]) if raster_uris else ""
    )
    is_inspecting_svg = bool(
        svg_uri
        and svg_uri.startswith("gs://")
        and state.inspect_svg_layers
        and state.inspect_svg_uri == svg_uri,
    )
    with me.box(
        style=me.Style(
            display="flex",
            flex_direction="column",
            align_items="center",
            gap=16,
            width="100%",
        ),
    ):
        if is_inspecting_svg and svg_uri:
            svg_layer_viewer(
                svg_uri=svg_uri,
                compact=True,
                key=f"lib_v1_svg_viewer_{svg_uri}",
            )
        elif image_url:
            is_transparent = bool(item.has_alpha or item.background == "transparent")
            me.image(
                src=image_url,
                style=me.Style(
                    width="100%",
                    height="auto",
                    border_radius="8px",
                    background=get_checkerboard_background()
                    if is_transparent
                    else None,
                ),
            )
        elif svg_uri and svg_uri.startswith("gs://"):
            svg_layer_viewer(
                svg_uri=svg_uri,
                compact=True,
                key=f"lib_v1_svg_only_{svg_uri}",
            )
        elif svg_uri:
            with me.box(
                style=me.Style(
                    display="flex",
                    flex_direction="column",
                    align_items="center",
                    gap=8,
                    padding=me.Padding.all(24),
                ),
            ):
                me.icon("layers", style=me.Style(font_size=48))
                me.text("Layered SVG (use Download SVG below)")

        if svg_uri:
            svg_label = (
                f"Layered SVG · {item.svg_layer_count} layers"
                if item.svg_layer_count
                else "Layered SVG"
            )
            with me.box(
                style=me.Style(
                    display="flex",
                    flex_direction="row",
                    align_items="center",
                    gap=12,
                    flex_wrap="wrap",
                    justify_content="center",
                ),
            ):
                pill(label=svg_label, pill_type="svg")
                if image_url and svg_uri.startswith("gs://"):
                    me.button_toggle(
                        key=svg_uri,
                        value="layers" if is_inspecting_svg else "preview",
                        buttons=[
                            me.ButtonToggleButton(label="Preview", value="preview"),
                            me.ButtonToggleButton(
                                label="Inspect Layers",
                                value="layers",
                            ),
                        ],
                        on_change=on_svg_inspect_toggle,
                        hide_selection_indicator=True,
                    )

        # Carousel controls - only show if there is more than one raster image.
        if num_images > 1:
            with me.box(
                style=me.Style(
                    display="flex",
                    align_items="center",
                    justify_content="center",
                    gap=16,
                ),
            ):
                me.button(
                    "Back",
                    on_click=on_prev,
                    disabled=state.current_index == 0,
                )
                me.text(f"{state.current_index + 1} / {num_images}")
                me.button(
                    "Next",
                    on_click=on_next,
                    disabled=state.current_index >= num_images - 1,
                )

    if item.rewritten_prompt:
        me.text(f'Rewritten Prompt: "{item.rewritten_prompt}"')
    else:
        me.text(f"Prompt: '{item.prompt or 'N/A'}'")
    if item.negative_prompt:
        me.text(f"Negative Prompt: '{item.negative_prompt}'")
    if item.critique:
        me.text(f"Critique: {item.critique}")

    # Conditionally display VTO input images
    if "virtual-try-on" in (item.model or ""):
        with me.box(style=me.Style(margin=me.Margin(top=16))):
            me.text(
                "Input Images",
                style=me.Style(font_weight="bold", margin=me.Margin(bottom=8)),
            )
            with me.box(
                style=me.Style(
                    display="flex",
                    flex_direction="row",
                    gap=16,
                    justify_content="center",
                ),
            ):
                # Person Image
                person_gcs_uri = item.person_image_gcs
                if person_gcs_uri:
                    with me.box(
                        style=me.Style(
                            display="flex",
                            flex_direction="column",
                            align_items="center",
                            gap=4,
                        ),
                    ):
                        me.text("Person Image")
                        person_url = create_display_url(person_gcs_uri)
                        me.image(
                            src=person_url,
                            style=me.Style(
                                width="200px",
                                height="auto",
                                border_radius="8px",
                            ),
                        )

                # Product Image
                product_gcs_uri = item.product_image_gcs
                if product_gcs_uri:
                    with me.box(
                        style=me.Style(
                            display="flex",
                            flex_direction="column",
                            align_items="center",
                            gap=4,
                        ),
                    ):
                        me.text("Product Image")
                        product_url = create_display_url(product_gcs_uri)
                        me.image(
                            src=product_url,
                            style=me.Style(
                                width="200px",
                                height="auto",
                                border_radius="8px",
                            ),
                        )
    if item.comment == "product recontext":
        with me.box(style=me.Style(margin=me.Margin(top=16))):
            me.text(
                "Source Images",
                style=me.Style(font_weight="bold", margin=me.Margin(bottom=8)),
            )
            with me.box(
                style=me.Style(
                    display="flex",
                    flex_direction="row",
                    gap=16,
                    justify_content="center",
                ),
            ):
                for uri in item.source_images_gcs:
                    me.image(
                        src=create_display_url(uri),
                        style=me.Style(
                            width="100px",
                            height="auto",
                            border_radius="8px",
                        ),
                    )
    with me.box(
        style=me.Style(
            display="flex",
            flex_direction="row",
            gap=10,
            margin=me.Margin(top=16),
        ),
    ):
        with me.content_button(
            on_click=on_click_permalink,
            key=item.id or "",  # Ensure key is not None
        ):
            with me.box(
                style=me.Style(
                    display="flex",
                    flex_direction="row",
                    align_items="center",
                    gap=5,
                ),
            ):
                me.icon(icon="link")
                me.text("permalink")

        if image_url and raster_uris:
            gcs_uri = raster_uris[state.current_index]
            state.current_index_gcsuri = gcs_uri
            filename = os.path.basename(gcs_uri.split("?")[0])
            download_button(
                url=gcs_uri,
                filename=filename,
                label="Download PNG" if svg_uri else "",
            )
            if not gcs_uri.split("?", 1)[0].lower().endswith(".svg"):
                omni_button(gcs_uri=gcs_uri)
                veo_button(gcs_uri=gcs_uri)
                edit_button(gcs_uri=gcs_uri)

        if svg_uri:
            svg_filename = os.path.basename(svg_uri.split("?")[0]) or "layered.svg"
            download_button(
                url=svg_uri,
                filename=svg_filename,
                label="Download SVG",
                key=f"svg_dl_{svg_filename}",
            )
