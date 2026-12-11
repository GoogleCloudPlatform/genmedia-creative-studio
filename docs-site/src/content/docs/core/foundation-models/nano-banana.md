---
title: "Gemini Image Generation (Nano Banana)"
description: "Conversational image generation, stateful multi-turn chaining, transparent PNG backgrounds, native 2K-8K upscaling, editable layered SVGs, interactive binary mask editing, custom WxH synthesis, native thinking controls, and Google Search grounding with Nano Banana."
---

The **Gemini Image Generation (Nano Banana)** workspace (`/nano-banana`) provides a studio for text-to-image synthesis, multi-image reference conditioning, stateful multi-turn iterative editing, transparent background generation, native 2K/4K/8K image upscaling, editable layered SVG generation, interactive binary mask editing, native thinking controls, and real-time **Google Search & Image Search grounding** using the Gemini image generation family—defaulting to **Gemini Nano Banana 3** (`gemini-nano-banana-3`, `global` endpoint).

![Gemini Image Generation (Nano Banana) Architecture](../assets/diagrams/foundation-nano-banana-light.webp)

## Source Architecture

| Layer | File Path | Responsibility |
| :--- | :--- | :--- |
| **Mesop Pages & State** | `pages/gemini_image_generation.py`, `state/gemini_image_generation_state.py`, `pages/banana_studio.py` (`PageState`) | Studio routes, state classes, multi-image reference uploaders (`up to 14` assets), model selector (`banana_button`), Generate / Upscale / Layered SVG / Mask Edit mode switch, stateful `Chained Session` banner, and Quick Prompt presets. |
| **Shared UI Components & Handlers** | `components/gemini_image/` (`controls.py`, `gallery.py`, `events.py`, `input_panel.py`, `actions_panel.py`, `output_panel.py`, `generation.py`, `page_handlers.py`, `state_helpers.py`), `components/mask_editor/` (`mask_editor.{py,js}`) | Model-driven aspect ratio / resolution / custom `W×H` / background (`Auto`/`Opaque`/`Transparent`) / output MIME / grounding / thinking controls, modular input/actions/output panels, interactive two-layer Lit binary mask canvas (brush, eraser, size, opacity, invert, undo, clear, PNG upload), generation & persistence pipeline, transparency checkerboard/light/dark backdrop switcher, C2PA viewer, paired **Download PNG** / **Download SVG** buttons, Thoughts, and Search Sources gallery. |
| **Model Adapter** | `models/gemini.py` (`generate_image_from_prompt_and_images`, `generate_image_via_interactions`, `normalize_binary_mask_png`) | Routes Nano Banana 3 Interactions workloads (`store=True`, `previous_interaction_id`, `background="opaque"\|"transparent"`, `task="upscale"`, `task="svg_layering"`, `base_image` + `mask_image` with `image_metadata` annotations) through the Vertex AI Interactions API (`Api-Revision: 2026-05-20`), while keeping legacy models and single-turn workflow callers on `generateContent`; normalizes binary PNG masks, partitions paired layered `.svg` and composite `.png` artifacts, detects RGBA transparency (`has_alpha`), stores outputs with true extensions to GCS, and generates lightweight RGBA/RGB thumbnails for high-res (`>1536px`) assets. |
| **Model Registry** | `config/gemini_image_models.py` (`GEMINI_IMAGE_MODELS`) | Declarative capability specification (aspect ratios, output sizes, custom dimensions, background modes, upscale target sizes, supported tasks `upscale`/`svg_layering`, `supports_mask_edit`, thinking levels, input MIME types, Interactions API flag, and Search Grounding support) per Nano Banana variant. |
| **Media Proxy & SVG Security** | `common/http_security.py`, `common/svg_sanitizer.py`, `components/svg_layer_viewer/`, `main.py` (`/media/...`, `/api/svg-layers`) | Emits `X-Content-Type-Options: nosniff` on all proxied media and forces `Content-Security-Policy: default-src 'none'; sandbox` + `Content-Disposition: attachment` on `image/svg+xml` (and XML/HTML) to prevent stored XSS. Interactive SVG layer inspection runs through `/api/svg-layers` with strict XML allowlist sanitization (`common/svg_sanitizer.py`, rejecting `DOCTYPE`/`ENTITY`, scripts, foreignObject, event handlers, and external URLs) and scriptless `<iframe sandbox="" srcdoc>` plates. |
| **Prompt Presets** | `config/banana_presets.py` | Curated library of creative prompt templates and multi-image composition patterns. |

## Supported Models (`config/gemini_image_models.py`)

| Display Name | Model ID | Max Reference Images | Output Sizes (`image_size`) | Aspect Ratios | Capabilities & Transport |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **Gemini Nano Banana 3 (Default)** | `gemini-nano-banana-3` | **14** | `1K`, `2K`, `4K`, `8K`, or custom `W×H` (`512`–`2048` px) | 14 presets (`1:1`–`21:9`, no `9:21`) | Interactions API (`store`, stateful `Continue`, `background=transparent`, native `2K`/`4K`/`8K` `upscale`, editable `svg_layering`, binary `mask_edit`); Web + Image Search; `MINIMAL`, `MEDIUM`, `HIGH` |
| **Gemini Nano Banana 2.1** | `gemini-nano-banana-2.1` | **14** | `1K`, `2K`, `4K` | 15 presets (adds `9:21`) | `generateContent`; Web + Image Search; `MINIMAL`, `HIGH` |
| **Gemini 3.1 Flash Image (Nano Banana 2)** | `gemini-3.1-flash-image` | **14** | `512`, `1K`, `2K`, `4K` | 14 presets (`1:1` to `8:1`) | `generateContent`; Web + Image Search; `MINIMAL`, `HIGH` |
| **Gemini 3.1 Flash-Lite Image (Nano Banana 2 Lite)** | `gemini-3.1-flash-lite-image` | **14** | `1K` | 14 presets (`1:1` to `8:1`) | `generateContent`; Thinking only (`MINIMAL`, `HIGH`) |
| **Gemini 3 Pro Image (Nano Banana Pro)** | `gemini-3-pro-image` | **14** | `1K`, `2K`, `4K` | Standard 10 presets (`1:1` to `21:9`) | `generateContent`; Web + Image Search |

## Key Capabilities

### 1. Multi-Image Reference Conditioning & Stateful Multi-Turn Chaining
* Upload up to **14 reference assets** (images, PDFs, or videos) or pick existing images from the Studio Library.
* On `/nano-banana` with **Nano Banana 3**, each Generate/Edit turn calls the Vertex Interactions API with `store=True` and captures the returned `interaction_id` (persisted on the Firestore `MediaItem`).
* Clicking **Continue** on a Nano Banana 3 result enters a stateful **Chained Session (`Turn N`)** passing `previous_interaction_id` on follow-up turns without re-uploading the prior image. Click **New Session** at any time to start fresh, or click **Upscale**, **Veo**, or **Omni** in the Actions row to promote the selected result. Legacy models retain stateless reference-image continuation.

### 2. Transparent Backgrounds (RGBA PNG) & Checkerboard Previews
* Both `/nano-banana` and `/banana-studio` expose a **Background** selector (`Auto`, `Opaque`, `Transparent`) for Nano Banana 3.
* Selecting **Transparent** automatically locks the **Output Format** to **PNG (`image/png`)**, routes through the Interactions API with `background="transparent"`, detects alpha channels on the returned image (`has_alpha`), and renders a theme-aware **Checker / Light / Dark** preview backdrop switcher in both the Studio gallery and the Library grid & detail viewer.

### 3. Native In-App Upscaling (`2K`, `4K`, `8K`)
* On `/nano-banana`, switching the top mode toggle to **Upscale** (or clicking **Upscale** in the Actions row) lets you select a source image and upscale it natively via Nano Banana 3 (`task="upscale"` with image-only `response_format`) to `2K`, `4K`, or `8K` in PNG or JPEG format.
* The standalone `/imagen-upscale` route remains available for backwards compatibility with a deprecation banner linking directly to `/nano-banana?mode=upscale`.

### 4. Editable Layered SVGs (`task="svg_layering"`)
* On `/nano-banana`, switching the top mode toggle to **Layered SVG** (or navigating to `/nano-banana?mode=svg_layering`) invokes Nano Banana 3 with `task="svg_layering"` (defaulting to `HIGH` thinking for clean layer separation).
* Nano Banana 3 returns paired artifacts: an editable vector `.svg` organized into named `<g id="...">` layers plus a composite `.png` preview. The Studio persists the raster `.png` preview in `gcs_uris` and stores the vector asset in `MediaItem.svg_uri` (with `svg_layer_count`), surfacing **Download PNG** and **Download SVG** actions and a **Layered SVG** pill in both `/nano-banana` and `/library_v2`.
* **Interactive SVG Layer Viewer (`<svg-layer-viewer>`):** Available on demand via **Inspect Layers** in both `/nano-banana` and the Library detail viewer (`/library_v2` & `/library`). Provides **2D Composite** and **3D Exploded** stack views (with Spread & Tilt sliders), Checker / Light / Dark backdrops, per-layer **Eye (Show/Hide)**, **Solo**, and **Opacity** controls, **Export Visible SVG**, and **Per-Layer Export** (isolated standalone `.svg` with minimal `<defs>` plus 1-click **Extract PNG/JPG** for embedded raster cutouts).
* For security, raw `.svg` files are never rendered inline via `<img>` and are always served from `/media` with `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, and `Content-Disposition: attachment`. Downstream raster actions (`Edit`, `Mask Edit`, `Veo`, `Omni`) operate exclusively on the composite PNG preview and are guarded against raw `.svg` URIs. The interactive layer inspector fetches strictly allowlist-sanitized XML via `/api/svg-layers` and renders each layer inside a scriptless `<iframe sandbox="" srcdoc>` frame.

### 5. Interactive Binary Mask Editing (`base_image` + `mask_image`)
* On `/nano-banana`, switching the top mode toggle to **Mask Edit** (or navigating to `/nano-banana?mode=mask_edit` or clicking **Mask Edit** in the Actions row on any generated image) opens the full-width **`<mask-editor>`** Lit canvas (`components/mask_editor/`).
* Paint editable regions (white `#FFFFFF`) and keep regions (black `#000000`) using **Brush**, **Eraser**, **Brush Size**, **Overlay Opacity**, **Invert**, **Undo** (`Ctrl/Cmd+Z`), **Clear**, or **Upload PNG**. You can also attach optional **Reference Media** to guide what is painted into the masked area.
* On submit, the backend prepares the base image for Nano Banana 3 via `ensure_opaque_base_image_png` (flattening transparent RGBA PNGs—such as Layered SVG composite previews or transparent-background stickers—onto an opaque white RGB PNG, applying EXIF orientation, and proportionally downscaling images exceeding `2048 px` on either edge), normalizes the mask via Pillow (`normalize_binary_mask_png`) into a strict lossless binary PNG matching the base image's exact pixel dimensions, uploads it to Cloud Storage, and calls Nano Banana 3 Interactions API (`Auto (Base)`, `1K`, or `2K`) with `image_metadata` `reference_type: "base_image"` and `"mask"` annotations. Both the base image and binary mask are recorded in `MediaItem.source_images_gcs` (`mode="mask_edit"`), and you can seamlessly flip back to the canvas (**Back to Mask Canvas**), chain onto the edited result (**Mask This Output**), or click **Continue** for stateful follow-up turns.

### 6. Up to `8K` Resolution, Custom `W×H` Dimensions & Output Format Control
* **Nano Banana 3 (`gemini-nano-banana-3`)** supports native `1K`, `2K`, `4K`, and **`8K`** sizing alongside 14 preset aspect ratios, or a **Custom Dimensions (`W×H`)** mode accepting exact pixel dimensions from `512×512` to `2048×2048` (mutually exclusive with preset `aspect_ratio`).
* Output format can be selected between **PNG** (`image/png`) and **JPEG** (`image/jpeg`), persisted with the matching file extension in Cloud Storage. High-resolution (`>1536px`) outputs automatically generate a lightweight `thumbnail_uri` (preserving RGBA PNG for transparent outputs) so Library grids stay fast while full-resolution assets are downloaded on demand.

### 7. Google Web & Image Search Grounding
* Toggling **Web Search** (`use_search=True`) and/or **Image Search** (`use_image_search=True`) grounds visuals in current events, landmarks, and real-world designs on both the Interactions API (`tools=[{"type": "google_search", ...}]`) and `generateContent`, displaying search suggestion chips and source links in the **Search Sources** panel.

### 8. Native Thinking Controls & C2PA Provenance
* Models supporting reasoning expose a **Thinking Level** selector (`Minimal`, `Medium`, `High` on Nano Banana 3) plus a **Show Thoughts** toggle that captures reasoning summaries (`thinking_summaries="auto"` on Interactions API or `part.thought == True` on `generateContent`) while skipping intermediate draft image parts.
* Embedded **C2PA Content Credentials** are extracted from generated image bytes and surfaced via the provenance badge overlay.
