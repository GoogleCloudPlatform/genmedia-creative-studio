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

"""Shared state helpers, presets loader, and UI constants for /nano-banana."""

import json
import re
import time
from pathlib import Path

import mesop as me

from common.analytics import analytics_logger
from common.prompt_template_service import prompt_template_service
from config.banana_presets import IMAGE_ACTION_PRESETS
from state.gemini_image_generation_state import PageState

CHIP_STYLE = me.Style(
    padding=me.Padding(top=4, right=12, bottom=4, left=12),
    border_radius=8,
    font_size=14,
    height=32,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def load_nano_banana_info() -> dict | None:
    """Load the 'About' section metadata for Gemini Image Generation."""
    about_path = _REPO_ROOT / "config" / "about_content.json"
    with about_path.open(encoding="utf-8") as f:
        about_content = json.load(f)
    return next(
        (
            s
            for s in about_content.get("sections", [])
            if s.get("id") == "gemini_image_generation"
        ),
        None,
    )


NANO_BANANA_INFO = load_nano_banana_info()


def get_all_image_presets() -> dict[str, list[dict]]:
    """Load dynamic image prompt templates and merge them with static presets."""
    all_presets = {k: [p.copy() for p in v] for k, v in IMAGE_ACTION_PRESETS.items()}

    try:
        dynamic_templates = prompt_template_service.load_templates(
            config_path="config/image_prompt_templates.json",
            template_type="image",
        )

        for template in dynamic_templates:
            t_dict = template.model_dump()
            category = t_dict.get("category", "custom").lower()

            if category not in all_presets:
                all_presets[category] = []

            existing_keys = {p["key"] for p in all_presets[category]}
            if t_dict["key"] not in existing_keys:
                all_presets[category].append(t_dict)

    except Exception as e:
        analytics_logger.error(f"Error loading dynamic prompt templates: {e}")

    return all_presets


def reset_mask_strokes(state: PageState) -> None:
    """Reset painted mask stroke data and trigger <mask-editor> canvas reset."""
    state.mask_data_url = ""
    state.mask_dimensions = ""
    state.mask_has_strokes = False
    state.mask_coverage_pct = 0.0
    state.mask_reset_token += 1


def clear_interaction_chain(state: PageState) -> None:
    """Clear stateful Interactions API multi-turn session fields."""
    state.active_interaction_id = ""
    state.chain_turn_count = 0
    state.is_chained_followup = False
    state.chained_preview_url = ""


def clear_generated_outputs(
    state: PageState,
    *,
    clear_has_alpha: bool = True,
) -> None:
    """Reset generated image, SVG, thoughts, grounding, and C2PA output state."""
    state.generated_image_urls = []
    state.generated_gcs_uris = []
    state.generated_image_captions = []
    state.generated_resolution = ""
    if clear_has_alpha:
        state.generated_has_alpha = False
    state.generated_svg_uri = ""
    state.generated_svg_layer_count = 0
    state.selected_image_url = ""
    state.generation_time = 0.0
    state.generation_complete = False
    state.thoughts = ""
    state.grounding_info = ""
    state.c2pa_manifests = {}


def parse_resolution_dims(resolution_str: str | None) -> tuple[int, int] | None:
    """Parse an arbitrary ``WIDTHxHEIGHT`` resolution string into ``(w, h)``."""
    if not resolution_str:
        return None
    match = re.match(r"^(\d+)[xX](\d+)$", resolution_str.strip())
    if not match:
        return None
    w, h = int(match.group(1)), int(match.group(2))
    if w <= 0 or h <= 0:
        return None
    return w, h


def get_appended_prompt(base_prompt: str, num_images: int) -> str:
    """Append the requested number of images suffix to the base prompt."""
    if num_images <= 1:
        return base_prompt

    suffix = f"Give me {num_images} images."

    if not base_prompt:
        return suffix

    if base_prompt.endswith((".", "!", "?")):
        return f"{base_prompt} {suffix}"
    return f"{base_prompt}. {suffix}"


def show_snackbar(state: PageState, message: str):
    """Display an auto-dismissing snackbar message at the bottom of the page."""
    state.snackbar_message = message
    state.show_snackbar = True
    yield
    time.sleep(3)
    state.show_snackbar = False
    yield
