# Copyright 2026 Google LLC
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

"""Mesop Python wrapper for the sandboxed Interactive SVG Layer Viewer component."""

import mesop as me


@me.web_component(path="./svg_layer_viewer.js")
def svg_layer_viewer(
    *,
    svg_uri: str,
    compact: bool = False,
    key: str | None = None,
):  # noqa: ANN201
    """Render a sandboxed 2D/3D SVG Layer Viewer with per-layer controls and exports."""
    return me.insert_web_component(
        key=key,
        name="svg-layer-viewer",
        properties={
            "svgUri": svg_uri or "",
            "compact": compact,
        },
    )
