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

"""Python wrapper for the interactive binary Mask Editor Lit web component."""

from collections.abc import Callable

import mesop as me


@me.web_component(path="./mask_editor.js")
def mask_editor(  # noqa: ANN201, PLR0913
    *,
    base_image_url: str = "",
    initial_mask_data_url: str = "",
    reset_token: int = 0,
    on_mask_change: Callable[[me.WebEvent], object] | None = None,
    key: str | None = None,
):
    """Render an interactive brush/eraser mask canvas exporting binary PNG masks."""
    return me.insert_web_component(
        key=key,
        name="mask-editor",
        properties={
            "baseImageUrl": base_image_url,
            "initialMaskDataUrl": initial_mask_data_url,
            "resetToken": reset_token,
        },
        events={
            "maskChangeEvent": on_mask_change,
        },
    )
