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

"""Page state definitions for the Gemini Image Generation (Nano Banana) workspace."""

from dataclasses import field

import mesop as me

from config.default import Default


@me.stateclass
class PageState:
    """Mesop Page State for Gemini Image Generation (/nano-banana)."""

    # Model & prompt
    selected_model: str = Default().GEMINI_IMAGE_GEN_MODEL
    prompt: str = ""
    num_images_to_generate: int = 0

    # Uploaded reference media
    uploaded_image_gcs_uris: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    uploaded_image_display_urls: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call

    # Mode & generation controls
    nb_mode: str = "generate"
    aspect_ratio: str = "1:1"
    image_size: str = "1K"
    use_custom_dimensions: bool = False
    custom_width: str = "1536"
    custom_height: str = "768"
    output_mime_type: str = "image/png"
    background: str = "auto"
    preview_backdrop: str = "checkerboard"
    use_search: bool = False
    use_image_search: bool = False
    include_thoughts: bool = False
    thinking_level: str = "HIGH"

    # Interactive binary mask editing state (NB3)
    mask_base_image_gcs_uri: str = ""
    mask_base_image_display_url: str = ""
    mask_data_url: str = ""
    mask_dimensions: str = ""
    mask_has_strokes: bool = False
    mask_coverage_pct: float = 0.0
    mask_reset_token: int = 0
    show_mask_editor_canvas: bool = True

    # Generated outputs & metadata
    generated_image_urls: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    generated_gcs_uris: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    generated_image_captions: list[str] = field(default_factory=list)  # pylint: disable=invalid-field-call
    generated_resolution: str = ""
    generated_has_alpha: bool = False
    generated_svg_uri: str = ""
    generated_svg_layer_count: int = 0
    selected_image_url: str = ""
    is_generating: bool = False
    generation_complete: bool = False
    generation_time: float = 0.0
    thoughts: str = ""
    grounding_info: str = ""
    c2pa_manifests: dict[str, str] = field(
        default_factory=dict,
    )  # Store as dict of strings (url -> json_str)

    # Multi-turn stateful Interactions session & sequence lineage
    previous_media_item_id: str | None = None
    active_interaction_id: str = ""
    chain_turn_count: int = 0
    is_chained_followup: bool = False
    chained_preview_url: str = ""

    # Suggested transformations
    suggested_transformations: list[dict] = field(default_factory=list)  # pylint: disable=invalid-field-call
    is_suggesting_transformations: bool = False

    # UI chrome
    show_snackbar: bool = False
    snackbar_message: str = ""
    info_dialog_open: bool = False
    initial_load_complete: bool = False
