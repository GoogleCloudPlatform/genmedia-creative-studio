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

import mesop as me


SIDENAV_MIN_WIDTH = 76  # Updated to match usage in page_scaffold via pages.styles
SIDENAV_MAX_WIDTH = 202  # Updated to match usage in page_scaffold via pages.styles

DEFAULT_MENU_STYLE = me.Style(align_content="left")

_FANCY_TEXT_GRADIENT = me.Style(
    color="transparent",
    background=(
        "linear-gradient(72.83deg,#4285f4 11.63%,#9b72cb 40.43%,#d96570 68.07%)"
        " text"
    ),
)

_BOX_STYLE = me.Style(
    background=me.theme_var("surface"),  # Use theme variable for background
    border_radius=12,
    box_shadow=me.theme_var("shadow_elevation_2"),  # Use theme variable for shadow
    padding=me.Padding.all(16),  # Simpler padding
    display="flex",
    flex_direction="column",
    margin=me.Margin(bottom=6),
)

# Styles moved from pages/styles.py
MAIN_COLUMN_STYLE = me.Style(
    display="flex",
    flex_direction="column",
    height="100%",
)

PAGE_BACKGROUND_STYLE = me.Style(
    background=me.theme_var("background"),
    height="100%",
    overflow_y="scroll",
    margin=me.Margin(bottom=20),
)

PAGE_BACKGROUND_PADDING_STYLE = me.Style(
    background=me.theme_var("background"),
    padding=me.Padding(top=24, left=24, right=24, bottom=24),
    display="flex",
    flex_direction="column",
    height="inherit",
)


def get_checkerboard_background(theme_mode: str = "light") -> str:
    """Return a theme-aware CSS checkerboard pattern for transparent PNG previews."""
    if theme_mode == "dark":
        return (
            "repeating-conic-gradient(#2c2f36 0% 25%, #1e2025 0% 50%) 50% / 20px 20px"
        )
    return "repeating-conic-gradient(#d8dce2 0% 25%, #f5f7fa 0% 50%) 50% / 20px 20px"


def get_preview_backdrop_background(
    backdrop: str = "checkerboard",
    theme_mode: str = "light",
) -> str:
    """Return the CSS background value for a transparent image preview backdrop."""
    if backdrop == "light":
        return "#f8f9fa"
    if backdrop == "dark":
        return "#181a1f"
    return get_checkerboard_background(theme_mode)
