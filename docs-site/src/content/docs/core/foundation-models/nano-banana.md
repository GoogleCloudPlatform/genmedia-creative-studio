---
title: "Gemini Image Generation (Nano Banana)"
description: "Conversational image generation, multi-reference editing, up to 8K & custom WxH synthesis, native thinking controls, and Google Search grounding with Nano Banana."
---

The **Gemini Image Generation (Nano Banana)** workspace (`/nano-banana`) provides a studio for text-to-image synthesis, multi-image reference conditioning, iterative editing, native thinking controls, and real-time **Google Search & Image Search grounding** using the Gemini image generation family—defaulting to **Gemini Nano Banana 3** (`gemini-nano-banana-3`, `global` endpoint).

![Gemini Image Generation (Nano Banana) Architecture](../assets/diagrams/foundation-nano-banana-light.webp)

## Source Architecture

| Layer | File Path | Responsibility |
| :--- | :--- | :--- |
| **Mesop Pages & State** | `pages/gemini_image_generation.py`, `pages/banana_studio.py` (`PageState`) | Studio UIs, multi-image reference uploaders (`up to 14` assets), model selector (`banana_button`), and Quick Prompt presets. |
| **Shared UI Components** | `components/gemini_image/` (`controls.py`, `gallery.py`, `events.py`) | Model-driven aspect ratio / resolution / custom `W×H` / output MIME / grounding / thinking controls, plus C2PA viewer, direct download, Thoughts, and Search Sources gallery. |
| **Model Adapter** | `models/gemini.py` (`generate_image_from_prompt_and_images`) | Builds multimodal `types.Part` contents, configures `ImageConfig` (`aspect_ratio`, `image_size`, `output_mime_type`), native `ThinkingConfig.thinking_level`, and `GoogleSearch` grounding, invokes `client.models.generate_content()`, stores outputs with true extensions to GCS, and generates lightweight thumbnails for high-res (`>1536px`) assets. |
| **Model Registry** | `config/gemini_image_models.py` (`GEMINI_IMAGE_MODELS`) | Declarative capability specification (aspect ratios, output sizes, custom dimensions, thinking levels, input MIME types, and Search Grounding support) per Nano Banana variant. |
| **Prompt Presets** | `config/banana_presets.py` | Curated library of creative prompt templates and multi-image composition patterns. |

## Supported Models (`config/gemini_image_models.py`)

| Display Name | Model ID | Max Reference Images | Output Sizes (`image_size`) | Aspect Ratios | Grounding & Thinking |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **Gemini Nano Banana 3 (Default)** | `gemini-nano-banana-3` | **14** | `1K`, `2K`, `4K`, `8K`, or custom `W×H` (`512`–`2048` px) | 14 presets (`1:1`, `3:2`, `2:3`, `3:4`, `4:3`, `1:4`, `4:1`, `4:5`, `5:4`, `1:8`, `8:1`, `9:16`, `16:9`, `21:9`) | Web + Image Search; `MINIMAL`, `MEDIUM`, `HIGH` |
| **Gemini Nano Banana 2.1** | `gemini-nano-banana-2.1` | **14** | `1K`, `2K`, `4K` | 15 presets (adds `9:21`) | Web + Image Search; `MINIMAL`, `HIGH` |
| **Gemini 3.1 Flash Image (Nano Banana 2)** | `gemini-3.1-flash-image` | **14** | `512`, `1K`, `2K`, `4K` | 14 presets (`1:1` to `8:1`) | Web + Image Search; `MINIMAL`, `HIGH` |
| **Gemini 3.1 Flash-Lite Image (Nano Banana 2 Lite)** | `gemini-3.1-flash-lite-image` | **14** | `1K` | 14 presets (`1:1` to `8:1`) | Thinking only (`MINIMAL`, `HIGH`) |
| **Gemini 3 Pro Image (Nano Banana Pro)** | `gemini-3-pro-image` | **14** | `1K`, `2K`, `4K` | Standard 10 presets (`1:1` to `21:9`) | Web + Image Search |

## Key Capabilities

### 1. Multi-Image Reference Conditioning & Iterative Editing
* Upload up to **14 reference assets** (images, PDFs, or videos) or pick existing images from the Studio Library.
* Any generated image in the output gallery includes a **Continue** action that promotes it into the reference slot for iterative refinement, a direct **Download** button, plus **Veo** and **Omni** buttons to send it straight into video generation.

### 2. Up to `8K` Resolution, Custom `W×H` Dimensions & Output Format Control
* **Nano Banana 3 (`gemini-nano-banana-3`)** supports native `1K`, `2K`, `4K`, and **`8K`** sizing alongside 14 preset aspect ratios, or a **Custom Dimensions (`W×H`)** mode accepting exact pixel dimensions from `512×512` to `2048×2048` (mutually exclusive with preset `aspect_ratio`).
* Output format can be selected between **PNG** (`image/png`) and **JPEG** (`image/jpeg`), persisted with the matching file extension in Cloud Storage. High-resolution (`>1536px`) outputs automatically generate a lightweight `thumbnail_uri` so Library grids stay fast while full-resolution assets are downloaded on demand.

### 3. Google Web & Image Search Grounding
* Toggling **Web Search** (`use_search=True`) and/or **Image Search** (`use_image_search=True`) attaches `types.Tool(google_search=types.GoogleSearch(search_types=...))` to `GenerateContentConfig`, grounding visuals in current events, landmarks, and real-world designs and displaying source links in the **Search Sources** panel.

### 4. Native Thinking Controls & C2PA Provenance
* Models supporting reasoning expose a **Thinking Level** selector (`Minimal`, `Medium`, `High` on Nano Banana 3) via native `types.ThinkingConfig(thinking_level=...)`, plus a **Show Thoughts** toggle that displays captured reasoning text (`part.thought == True`) while skipping intermediate draft image parts.
* Embedded **C2PA Content Credentials** are extracted from generated image bytes and surfaced via the provenance badge overlay.
