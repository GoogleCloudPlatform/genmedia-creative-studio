---
title: "Changelog & Notices"
---

All notable changes to GenMedia Creative Studio are documented on this page.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and [Common Changelog](https://common-changelog.org/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

> For Model Context Protocol (MCP) server releases (`mcp-v3.x`), see [`experiments/mcp-genmedia/mcp-genmedia-go/CHANGELOG.md`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/experiments/mcp-genmedia/mcp-genmedia-go/CHANGELOG.md).

> Entries before 1.14.0 are consolidated: intermediate patch releases (for example 1.3.x, 1.5.x, 1.7.3–1.7.5, and 1.8.1–1.8.5) are folded into the nearest documented version, so an entry may include changes merged after its listed date.

## [Unreleased]

## [1.31.1] - 2026-12-18

### Added
- **Interactive SVG Layer Viewer (`components/svg_layer_viewer/`):** Add a reusable Lit `<svg-layer-viewer>` web component mounted in both `/nano-banana` (`components/gemini_image/gallery.py`) and Library v1/v2 (`components/library/image_details.py`, `components/media_detail_viewer/media_detail_viewer.js`) with **2D Composite** and **3D Exploded Stack** views (spread and tilt controls), **Eye / Solo / Opacity** per-layer toggles, **Checker / Light / Dark** backdrops, dark-mode-safe `--sys-*` theme tokens, and per-layer **SVG** plus embedded **PNG/JPG** extraction downloads (`gmcs-etk`, [#2268]).

### Security
- **Sandboxed `/api/svg-layers` Sanitizer & Iframe Rendering:** Add `common/svg_sanitizer.py` and the authenticated, fail-closed bucket-allowlist-checked `GET /api/svg-layers` endpoint in `main.py` rejecting XML `DOCTYPE`/`ENTITY` (XXE), stripping scripts/event handlers/external URIs via a strict static-SVG allowlist, enforcing size bounds, and rendering sanitized layers inside scriptless `sandbox=""` `iframe[srcdoc]` plates; document the control in `compliance/oscal/component-definition.json` (`sc-8`) (`gmcs-etk`, [#2268]).

## [1.31.0] - 2026-12-18

### Changed
- **Gemini Helium Flash-Tier Default & Interactive Helper Thinking:** Adopt `gemini-helium` as the default Flash-tier model across Core App reasoning (`MODEL_ID` and `CHARACTER_CONSISTENCY_GEMINI_MODEL`), audio analysis (`GEMINI_AUDIO_ANALYSIS_MODEL_ID`), image and VTO critique (`GEMINI_CRITIQUE_MODEL_ID`, retiring `gemini-3-flash-preview`), Storyboarder Narrative Writer (`GEMINI_STORYBOARDER_NARRATIVE_MODEL_ID`, retiring `gemini-3.5-flash-lite`), Writers Workshop's Flash option (`GEMINI_WRITERS_WORKSHOP_MODELS`, replacing `gemini-3.8-flash`), Cloud Run/GKE Terraform defaults, and `scripts/smoke_test.sh`; add `helper_thinking_config()` (`models/model_setup.py`) to apply guarded `thinking_level="LOW"` on latency-sensitive background helpers while leaving Writers Workshop and Storyboarder at default thinking (`gmcs-1y4`, [#2279]).
- **Modular Nano Banana Page Architecture:** Decompose `pages/gemini_image_generation.py` (from 2,090 to 286 lines) into `state/gemini_image_generation_state.py` and focused UI/handler modules under `components/gemini_image/` (`state_helpers`, `input_panel`, `actions_panel`, `output_panel`, `generation`, `page_handlers`) (`gmcs-38v.2`, [#2266]).

### Fixed
- **NB3 Mode-Switch Image Continuity & Layered SVG Action:** Preserve the active raster image symmetrically when switching between `Generate / Edit`, `Upscale`, `Layered SVG`, and `Mask Edit` modes on `/nano-banana`, and add a 1-click **Layered SVG** shortcut in the output Actions row (`gmcs-6t6`, [#2267]).

## [1.30.0] - 2026-12-11

### Added
- **Interactive Binary Mask Editor (`components/mask_editor/`, Phase 4):** Add a zero-taint two-layer Lit `<mask-editor>` canvas web component featuring **Brush**, **Eraser**, **Brush Size**, **Overlay Opacity**, **Invert**, **Undo** (`Ctrl/Cmd+Z`), **Clear**, and **Upload PNG** controls that exports strict lossless binary PNG masks (`#FFFFFF` = edit, `#000000` = keep) matching the base image's exact pixel dimensions (`gmcs-cjw.4`, [#2264]).
- **NB3 Binary Mask Editing Mode on `/nano-banana`:** Add `supports_mask_edit` on `gemini-nano-banana-3` (`config/gemini_image_models.py`), server-side Pillow mask normalization (`normalize_binary_mask_png` / `decode_mask_data_url`) and `base_image` + `mask_image` Interactions API `image_metadata` annotations preserved via `extra_body["input"]` (`models/gemini.py`), a **Mask Edit** mode toggle (`?mode=mask_edit`) with optional Reference Media and a 1-click **Mask Edit** / **Mask Output** shortcut in the Actions row (`pages/gemini_image_generation.py`, `components/gemini_image/{controls,events}.py`), and `source_images_gcs` persistence of both base and mask assets (`gmcs-cjw.4`, [#2264]).

## [1.29.0] - 2026-12-11

### Added
- **Gemini Nano Banana 3 Editable Layered SVGs (`task="svg_layering"`, Phase 3):** Register `"svg_layering"` on `gemini-nano-banana-3` (`config/gemini_image_models.py`), add a **Layered SVG** toggle mode on `/nano-banana` (`pages/gemini_image_generation.py`, `components/gemini_image/{controls,events,gallery}.py`, supporting `?mode=svg_layering`), partition multi-step Interactions responses into raster composite `.png` previews (`gcs_uris`) plus editable layered `.svg` downloads (`metadata_out["svg_uris"]` and regex-counted `svg_layer_counts`), and persist `svg_uri` / `svg_layer_count` on `MediaItem` (`common/metadata.py`) (`gmcs-cjw.3`, [#2262]).
- **Multi-Artifact Library & Dual PNG/SVG Downloads:** Add customizable button labels on `<download-button>` (`components/download_button/`) to surface paired **Download PNG** and **Download SVG** actions alongside a **Layered SVG** pill in `/nano-banana` and `/library_v2` (`components/media_tile/`, `components/media_detail_viewer/`, `components/library/{grid_parts,image_details}.py`, `pages/library_v2.py`), while guarding raster-only downstream actions (`Edit`, `Veo`, `Omni`) against `.svg` URIs (`gmcs-cjw.3`, [#2262]).

### Security
- **Sandboxed `/media` Proxy for SVG, XML, and HTML:** Add `build_media_proxy_headers` in `common/http_security.py` and wire `/media/{bucket_name}/{object_path}` in `main.py` to emit `X-Content-Type-Options: nosniff` on all proxied media and enforce `Content-Security-Policy: default-src 'none'; sandbox` plus `Content-Disposition: attachment` (with header-injection-safe filenames) on `image/svg+xml`, XML, and HTML responses, while updating `add_global_csp` to preserve stricter route-level CSP headers; document the control in `compliance/oscal/component-definition.json` (`sc-8`) (`gmcs-cjw.3`, [#2262]).

### Fixed
- **Python `google-genai` 2.22.0 Interactions `image_config.task` Serialization:** Pass `generation_config` via `extra_body={"generation_config": ...}` whenever `image_config` is present in `models/gemini.py::_build_nb3_interaction_request`, preventing Speakeasy's `ImageConfig.serialize_model()` from silently stripping `task` (`"upscale"` and `"svg_layering"`), and raise `_NB3_INTERACTIONS_TIMEOUT_SECONDS` to `480.0`s for complex `HIGH`-thinking layered SVG synthesis (`gmcs-cjw.3`, [#2262]).

## [1.28.0] - 2026-12-11

### Added
- **Gemini Nano Banana 3 Interactions API Adapter (Phase 2):** Add `generate_image_via_interactions` in `models/gemini.py` (sending `Api-Revision: 2026-05-20` over `google-genai` `client.interactions.create`) supporting transparent backgrounds (`background="transparent"` with PNG enforcement and RGBA alpha detection), native `2K`/`4K`/`8K` upscaling (`task="upscale"` with image-only `response_format`), stateful multi-turn sessions (`store=True` + `previous_interaction_id`), thought summaries (`thinking_summaries="auto"`), and Google Search grounding (`gmcs-cjw.2`, [#2260]).
- **Transparent Backgrounds & Checkerboard Previews:** Add the **Background** (`Auto` / `Opaque` / `Transparent`) selector with automatic PNG locking to both `/nano-banana` (`pages/gemini_image_generation.py`) and `/banana-studio` (`pages/banana_studio.py`), plus a **Checker / Light / Dark** backdrop toggle in the shared gallery (`components/gemini_image/gallery.py`) and transparency checkerboard + **Transparent** pill support in the Library grid (`components/media_tile/`) and detail viewer (`components/media_detail_viewer/`, `pages/library_v2.py`) (`gmcs-cjw.2`, [#2260]).
- **In-App NB3 Upscaling & Stateful Continue Chaining:** Add a **Generate / Edit** | **Upscale** mode toggle, a 1-click **Upscale** shortcut in the Actions row, and stateful **Chained Session (`Turn N`)** continuation with a **New Session** unchain control on `/nano-banana`, persisting `interaction_id`, `background`, and `has_alpha` on `MediaItem` (`common/metadata.py`) (`gmcs-cjw.2`, [#2260]).

### Changed
- **Imagen 4 Upscale Deprecation Banner:** Add a non-breaking deprecation banner on `/imagen-upscale` (`pages/imagen_upscale.py`) linking directly to `/nano-banana?mode=upscale` (`gmcs-cjw.2`, [#2260]).

### Fixed
- **Banana Studio Gallery `app_state` Binding:** Bind `app_state = me.state(AppState)` inside `pages/banana_studio.py::gemini_image_gen_page_content` before passing it to `gemini_image_gallery` (`gmcs-cjw.2`, [#2260]).

## [1.27.0] - 2026-12-08

### Added
- **Gemini Nano Banana 3 (Phase 1):** Register `gemini-nano-banana-3` (`nano-banana-3`, `global` endpoint) in `config/gemini_image_models.py` with its 14 preset aspect ratios (excluding `9:21`), `1K`/`2K`/`4K`/`8K` output sizes, custom `WIDTHxHEIGHT` (`512`–`2048` px, mutually exclusive with `aspect_ratio`), native `ThinkingConfig.thinking_level` (`MINIMAL`, `MEDIUM`, `HIGH`), `output_mime_type` (`PNG`/`JPEG`) with true file extensions, and lightweight thumbnail generation for high-resolution (`>1536px`) assets in the Library grid (`gmcs-cjw.1`, [#2235]).

### Changed
- **Default Gemini Image Models:** Promote `GEMINI_IMAGE_GEN_MODEL`, `INTERIOR_DESIGN_IMAGE_MODEL`, `OBJECT_ROTATION_IMAGE_MODEL`, and Storyboarder's default image model to `gemini-nano-banana-3`, and surface `GEMINI_IMAGE_GEN_MODEL` / `GEMINI_IMAGE_GEN_LOCATION` in `/config` (`gmcs-cjw.1`, [#2235]).
- **Consolidated Nano Banana UI Components:** Consolidate `/nano-banana` (`pages/gemini_image_generation.py`) and `/banana-studio` (`pages/banana_studio.py`) onto shared `components/gemini_image/controls.py` and `gallery.py` with model-driven aspect ratios, custom dimensions, output format, Web + Image Search toggles, Show Thoughts + Thinking Level selector, fixed `grounding_chunks` source links, and a direct download button (`gmcs-cjw.1`, [#2235]).

### Fixed
- **Retro Games Image Unpacking:** Fix the 4-tuple unpack mismatch on `generate_image_from_prompt_and_images` in `workflows/retro_games/backend.py`, and populate `thumbnail_uri`, `mime_type`, `model`, and `image_size` in `common/metadata.py::get_media_for_page_optimized` (`gmcs-cjw.1`, [#2235]).

## [1.26.0] - 2026-11-10

### Added
- **Character Sheet Prompt Presets:** Add a Turnaround / Camera Coverage / Custom button toggle to the Character Sheet page. Turnaround keeps the original multi-view prompt, Camera Coverage generates a seven-panel cinematography multipanel (ECU, CU, MS, CS, FS, LS, OTS) with an optional character description, and Custom lets you edit the full prompt (seeded from the preset you were on). Presets are config-driven in `config/character_sheet_prompts.py`, and the chosen preset is recorded in the Library item comment (`gmcs-a8r`, [#2174]).

## [1.25.0] - 2026-11-09

### Added
- **Shared Library Setting:** Add the `SHARED_LIBRARY` admin setting (default `true`) so items from the Library's "All Users" view open in the detail viewer for any authenticated user instead of failing with "Could not load media item details". Reads stay fail-closed for unauthenticated callers, and edit, overwrite and delete remain owner-only. Set `SHARED_LIBRARY=false` for strict owner-only reads, which also hides the "All Users" toggle (`gmcs-gh6`, [#2170]).

## [1.24.0] - 2026-11-09

### Changed
- **Storyboarder Narrative Writer Models:** Make the Storyboarder Narrative Writer selector config-driven (`GEMINI_STORYBOARDER_NARRATIVE_MODELS` and `GEMINI_STORYBOARDER_NARRATIVE_MODEL_ID`), defaulting to `gemini-3.8-flash` alongside `gemini-4-argon` and `gemini-3.5-flash-lite`, and remove the retired `gemini-3.0-pro` option (`gmcs-71i`, [#2168]).

### Security
- **GitHub Actions Gemini Workflows:** Remove shell execution tools (`run_shell_command`) from untrusted issue triage, invoke, and review workflows (`gemini-triage.yml`, `gemini-scheduled-triage.yml`, `gemini-invoke.yml`, `gemini-review.yml`) so prompt inputs are passed inline without shell expansion (`gmcs-vdg`, [#2163], [#2166]). These workflow-only changes did not bump the Core version and shipped between 1.23.0 and 1.24.0.

## [1.23.0] - 2026-11-09

### Changed
- **Workflow Video Defaults:** Default `INTERIOR_DESIGN_VIDEO_MODEL` and `OBJECT_ROTATION_VIDEO_MODEL` to `gemini-omni-1.2-flash` via a unified `models/workflow_video.py` router that supports both `gemini-omni-*` (image-to-video and reference-to-video) and `veo-*` models (`gmcs-eyp`, [#2162]).

## [1.22.1] - 2026-11-09

### Fixed
- **Object Rotation Library Chooser:** Wire all five Object Rotation upload slots (main + 4 views) to the shared `library_chooser_button` with unique keys, remove the legacy bare-list state field that triggered Mesop deserialization errors, filter failed/URI-less items from chooser pages, and pre-sign display URLs in parallel (`warm_display_urls`) (`gmcs-0l1`, [#2159]).

## [1.22.0] - 2026-11-09

### Added
- **Veo Page Omni Banner:** Add a `components/omni_hint/omni_hint.py` banner on the Veo page linking users to `/gemini-omni` (`gmcs-eyp`, [#2158]).

### Changed
- **Action Button Ordering:** Render the **Omni** send-to button before **Veo** across Virtual Try-On, Imagen, Interior Design, and Library image-detail action rows (`gmcs-eyp`, [#2158]).

## [1.21.0] - 2026-11-06

### Changed
- **Writers Workshop Model Picker:** Populate the Gemini Writers Workshop model selector from `GEMINI_WRITERS_WORKSHOP_MODELS` (defaulting to `gemini-4-argon,gemini-3.8-flash` with `GEMINI_WRITERS_WORKSHOP_MODEL_ID=gemini-4-argon` preselected) and reset stale session selections on load (`gmcs-2b7`, [#2157]).
- **Workflow Image Defaults:** Default `INTERIOR_DESIGN_IMAGE_MODEL` and `OBJECT_ROTATION_IMAGE_MODEL` to `gemini-nano-banana-2.1` (`gmcs-2b7`, [#2157]).

## [1.20.2] - 2026-11-06

### Fixed
- **Action Row Layout:** Stack the **Omni** and **Veo** send-to buttons vertically on the Nano Banana and Gemini Image Generation pages so the Actions row fits inside the left panel without horizontal overflow (`gmcs-6l5`, [#2156]).

## [1.20.1] - 2026-11-06

### Security
- **HTTP Security Middleware:** Add `common/http_security.py` enforcing `403 Forbidden` responses on authorization denials, `Strict-Transport-Security` (HSTS) headers, request correlation IDs, and sanitized error responses without internal stack or exception leakage (`gmcs-0lo`, [#2155]).

## [1.20.0] - 2026-11-06

### Added
- **Cached V4 Signed Display URLs:** Serve Library v2 media via 50-minute cached V4 signed URLs (`common/utils.py`) with parallel batch warming (`warm_display_urls`) when the media proxy is disabled, and guard empty/error tiles in `media_tile.js` (`gmcs-oi4`, [#2154]).

## [1.19.1] - 2026-11-06

### Security
- **Signed URL Endpoint Hardening:** Restrict `/api/get_signed_url` to authenticated callers and the application's configured GCS buckets (`_is_proxy_bucket_allowed`) (`gmcs-oi4.3`, [#2153]).

## [1.19.0] - 2026-11-06

### Added
- **Library v2 Media Viewer Omni Action:** Add a **Send to Omni** button next to **Veo** in the Library v2 media detail viewer (`gmcs-4x6`, [#2152]).

## [1.18.0] - 2026-11-06

### Added
- **Cross-App Send-to-Omni Buttons:** Add the **Omni** send-to button alongside **Veo** across Imagen, Gemini Image Generation, Interior Design, Virtual Try-On, and Library image details (`gmcs-w7x`, [#2151]).

## [1.17.0] - 2026-11-06

### Added
- **Nano Banana Send-to-Omni Button:** Add reusable `components/omni_button/omni_button.py` and wire a **Send to Omni** action on the Nano Banana Studio page (`gmcs-vs6`, [#2150]).

## [1.16.1] - 2026-11-05

### Fixed
- **Gemini Omni Reference-to-Video & Follow-Ups:** Send an explicit `task="reference_to_video"` field on initial ref2v requests and omit the task field on multi-turn chat follow-ups (`gmcs-csx`, [#2144]).

## [1.16.0] - 2026-11-05

### Added
- **Gemini Omni First/Last Frame Mode:** Add `first_last_frame` video interpolation mode to the Gemini Omni studio with start and end frame uploaders (`gmcs-qw3`, [#2143]).

## [1.15.0] - 2026-11-05

### Changed
- **Storyboarder Default Video Model:** Default Storyboarder scene video generation to `gemini-omni-1.2-flash` via `models/storyboard_video.py` while preserving Veo compatibility (`gmcs-04u`, [#2141]).

## [1.14.0] - 2026-11-05

_Major feature, infrastructure, and security consolidation spanning the repository rebrand to `genmedia-creative-studio`, modular Terraform + GKE deployment, IAP JWT verification, Nano Banana 2.1, and Gemini Omni 1.2 Flash._

### Added
- **Gemini Omni 1.2 Flash Default & Extend/Upscale Modes:** Add `gemini-omni-1.2-flash` as the default Omni model with `extend` and `upscale` video generation modes (`gmcs-f3b`, `gmcs-7cy`, [#2130], [#2140]).
- **Virtual Try-On Placement Critique:** Add Gemini-as-judge garment placement and fit critique workflow (`models/vto_critique.py`, `pages/vto.py`) (`gmcs-0px`, [#2097]).
- **Reviewable Failed Image Generations:** Persist failed Gemini image generation exceptions as reviewable `MediaItem` entries in Firestore (`gmcs-qnb`, [#2096]).
- **Nano Banana 2.1 Default Image Model:** Add `gemini-nano-banana-2.1` as the default image model across Nano Banana Studio and Gemini Image Generation ([#1986]).
- **Veo Deterministic Seed Control:** Expose `seed` parameter in the Veo UI and backend generation pipeline ([#1780]).
- **Foundation Models & Creative Workflows Documentation:** Add 17 dedicated Starlight documentation pages with light/dark Luminous Graphviz architecture diagrams covering all Foundation Models and Creative Workflows, plus a self-service GKE Autopilot deployment guide (`gmcs-ice`, `gmcs-h26`, [#2084], [#2086], [#2138]).
- **Modular `deploy/` Infrastructure & GKE Autopilot Support:** Decompose Terraform into reusable modules (`artifact-registry`, `cloud-run-service`, `data-stores`, `iam`, `networking-lb`, `project-services`, `secret-manager`, `gke-cluster`, `gke-workload`) under `deploy/`, add `deploy/scripts/deploy.sh` (`--target cloudrun|gke`), and support immutable versioned container tags in Artifact Registry ([#1883], [#1884], [#1895]–[#1900], [#1902]–[#1905]).

### Changed
- **Breaking (Repository Rename):** Rename canonical repository, Go module paths, Starlight base URL (`/genmedia-creative-studio/`), and package metadata from `vertex-ai-creative-studio` to `GoogleCloudPlatform/genmedia-creative-studio` (`gmcs-85f`, [#1908]).
- **Durable Text Model Migration:** Migrate core text generation and workflow notebooks from `gemini-2.x` to `gemini-3.5-flash` ([#1945]).
- **Virtual Model Prompt Helper:** Route virtual try-on prompt generation helpers to Nano Banana ([#1855]).
- **Gemini Omni Structured Output:** Send Omni `aspect_ratio` and `duration` via Interactions API `response_format` (`gmcs-aw4`, [#2137]).

### Removed
- **Legacy `gemini-2.5-flash-image` Model:** Remove `gemini-2.5-flash-image` as a selectable image generation model in favor of `gemini-nano-banana-2.1` and the Gemini 3.x image series ([#1992], [#1993]).
- **Decommissioned Arena Experiment:** Decommission and remove `archive/arena` ([#1970], [#2072]).

### Fixed
- **Gemini Omni Input Validation & Error Reporting:** Require per-mode input media before generating ([#1937]) and surface plural `errors[]` payloads from failed Interactions API calls (`gmcs-7vz`, [#2136]).
- **Web Components Static Mount:** Remove redundant `/__web-components-module__` `StaticFiles` mount from `main.py` ([#2073]).

### Security
- **Verified IAP JWT Identity & ASGI→WSGI Bridge:** Verify IAP JWT assertions (`common/verified_identity.py`) as the sole identity source in `iap` mode, retire raw plaintext email headers, wire `IAP_JWT_AUDIENCE` and fail-closed `APP_ENV` guards in Cloud Run Terraform, and bridge verified identity across the ASGI→WSGI boundary ([#1923], [#2079], [#2083]).
- **Server-Side Ownership Authorization & Bucket Allowlists:** Enforce server-side ownership checks (`common/authz.py`, `common/task_auth.py`) across Firestore mutations, workflow media reads, `get_media_item_by_id`, `get_media_for_chooser`, and Veo task/status routes, and enforce GCS bucket allowlists on `/api/get_media` ([#1920], [#1930], [#1971], [#1980], [#1982], [#1983]).

## [1.13.1] - 2026-09-14

### Added
- **Gemini Omni 1.1 Flash & Resolution Selector:** Upgrade default Omni model to `gemini-omni-1.1-flash-preview` and expose output resolution controls (`360p`, `720p`, `1080p`, `4k`) ([#1753]).
- **Starlight Catppuccin Theme:** Adopt `@catppuccin/starlight` (Latte/Mocha) across the documentation hub ([#1756]).

### Fixed
- **Configuration & Route Guards:** Define `EDIT_IMAGES_ENABLED` to gate the Object Rotation route ([#1872]), source Shop the Look Veo dropdown options from `VEO_MODELS` ([#1871]), fix Veo `negative_prompt` state propagation ([#1870]), and unwrap `WebEvent` payloads in Omni GCS uploader handlers ([#1844]).

## [1.13.0] - 2026-08-11

_Notice: In August 2026, repository history on `main` was scrubbed with `git-filter-repo` to remove historical compiled binaries, reducing clone size by ~60% (from ~400 MB to ~160 MB)._

<details>
<summary>Historical Notice: Git History Reset Instructions for Pre-August 2026 Clones</summary>

If you have a local clone created prior to August 9, 2026 that fails to pull due to rewritten commit history:

**Option 1: Fast Reset (No uncommitted local changes)**
```bash
git fetch origin
git checkout main
git reset --hard origin/main
git clean -fd
```

**Option 2: Fresh Clone (Recommended)**
```bash
git clone git@github.com:GoogleCloudPlatform/genmedia-creative-studio.git
```

**Option 3: Rebase an In-Flight Feature Branch**
```bash
git fetch origin
git rebase --onto origin/main <old-base-commit> <your-feature-branch>
```
</details>

### Added
- **Telemetry & Billing Instrumentation:** Add structured logging, canonical error taxonomy, and per-model billing unit capture across Chirp 3 HD, Gemini, Gemini TTS, and GCS storage ([#1638], [#1639]).
- **Image-Aware Veo Prompt Rewriter:** Inspect reference images in image-to-video, first/last frame, and reference-to-video Veo prompt rewriting ([#1642], [#1647]).
- **Automated Boot Smoke Testing:** Add `scripts/smoke_test.sh` and Python 3.14 pytest CI workflow ([#1645], [#1648], [#1661]).

### Changed
- **GA Veo 3.1 & Nano Banana Migration:** Standardize video generation on GA Veo 3.1 (`veo-3.1-fast`, `veo-3.1`, `veo-3.1-lite`), migrate Character Consistency image editing to Nano Banana (`gemini-3.1-flash-image`), and lock Omni turn settings on follow-ups ([#1646], [#1652], [#1656], [#1659], [#1707]).

### Deprecated
- **Imagen Models:** Deprecate legacy Imagen endpoints across Google Cloud and Vertex AI (shut down August 17, 2026) in favor of Nano Banana (Gemini Image Generation). See the [Imagen models migration guide](https://firebase.google.com/docs/ai-logic/imagen-models-migration?api=dev) ([#1651], [#1654], [#1655], [#1758]).

## [1.12.3] - 2026-07-10

### Added
- **Gemini Omni Library Chooser:** Add library media chooser integration to Gemini Omni upload controls (`gmcs-dfv`, [#1549]).

## [1.12.2] - 2026-07-10

### Fixed
- **Pixie Compositor & Library Tiles:** Fix Pixie Compositor connection context reuse when layering video/audio and resolve Library v2 `list[dataclass]` state serialization crashes (`gmcs-jd9`, `gmcs-mzx`, [#1547]).

## [1.12.1] - 2026-07-09

### Added
- **Gemini 3.1 Flash-Lite Image (Nano Banana 2 Lite):** Add `gemini-3.1-flash-lite-image` support with `1K` image size capability (`gmcs-qpz`, `gmcs-awy`, [#1544]).

## [1.12.0] - 2026-07-08

### Added
- **Gemini Omni Video Studio:** Integrate Gemini Omni Flash video generation and multi-turn editing workspace with GCS signed URL uploads (`gmcs-f09`, `gmcs-65v`, [#1542]).

## [1.11.0] - 2026-06-25

### Added
- **Library v2 & Async Veo Thumbnails:** Modernize the Asset Library (`library_v2`) and generate video thumbnails asynchronously via Cloud Tasks with thread fallback ([#1501], [#1508]).

## [1.10.0] - 2026-06-01

### Added
- **Gemini Image GA & Video Support:** Upgrade Gemini Image models to GA schema with dynamic file upload UI and thumbnail support (`gmcs-lx2`, [#1447]).

## [1.9.0] - 2026-05-24

### Added
- **Starlight Documentation Hub:** Migrate deployment guides, architecture diagrams, and MCP documentation to the Astro Starlight documentation hub ([#1340], [#1428]).

## [1.8.0] - 2026-04-15

### Added
- **Gemini 3.1 TTS Default & Configurable Workflows:** Set Gemini 3.1 TTS as default and add configurable model/duration overrides for Interior Design and Object Rotation ([#1277], [#1366], [#1367], [#1379], [#1390]).

## [1.7.6] - 2026-04-06

### Changed
- **Veo 3.1 GA Defaults & Workflow Fixes:** Update Veo defaults to GA 3.1 models, add retry image critique, deprecate Product in Scene, and fix Lyria and Character Consistency routing ([#1226], [#1233], [#1234], [#1235]).

## [1.6.0] - 2026-04-02

### Added
- **Veo 3.1 Lite & Dynamic Versioning:** Add Veo 3.1 Lite model support and combine build-time JSON metadata with dynamic `pyproject.toml` package versioning (`gmcs-g13`, [#1215]).

## [1.4.0] - 2026-01-15

### Added
- **Veo 3.1 GA Discovery Matrix & C2PA Provenance:** Integrate Veo 3.1 GA capabilities, video extension actions, and server-side C2PA Content Credentials inspection ([#960]).

[1.31.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/6287cfb6
[1.30.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/b97d3513
[1.29.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/d40508e5
[1.28.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/19634cad
[1.27.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/1bb6257c
[1.26.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/7b37b75c
[1.25.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/a17a4caa
[1.24.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/85dbcc79
[1.23.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/cbe07a61
[1.22.1]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/f3fcaed1
[1.22.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/f7a4f3e9
[1.21.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/ee2e3929
[1.20.2]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/d67103df
[1.20.1]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/f94bffad
[1.20.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/7c0fadcb
[1.19.1]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/e894e63c
[1.19.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/2cb4b8b2
[1.18.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/96455c2a
[1.17.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/2a21bac9
[1.16.1]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/aa05f70c
[1.16.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/50920a76
[1.15.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/998acfd6
[1.14.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/a3a998a6
[1.13.1]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/ae4be8ca
[1.13.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/8e6be155
[1.12.3]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/e3785236
[1.12.2]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/752d3978
[1.12.1]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/2bc025ae
[1.12.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/45ff7e55
[1.11.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/b8e7325c
[1.10.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/cf673467
[1.9.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/10754daf
[1.8.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/22bf295d
[1.7.6]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/e8f687ca
[1.6.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/45f3d87e
[1.4.0]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/commit/c58dd1e0
[#2279]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2279
[#2268]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2268
[#2267]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2267
[#2266]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2266
[#2264]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2264
[#2262]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2262
[#2260]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2260
[#2235]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2235
[#2174]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2174
[#2170]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2170
[#2168]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2168
[#2166]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2166
[#2163]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2163
[#2162]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2162
[#2159]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2159
[#2158]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2158
[#2157]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2157
[#2156]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2156
[#2155]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2155
[#2154]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2154
[#2153]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2153
[#2152]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2152
[#2151]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2151
[#2150]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2150
[#2144]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2144
[#2143]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2143
[#2141]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2141
[#2140]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2140
[#2138]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2138
[#2137]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2137
[#2136]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2136
[#2130]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2130
[#2097]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2097
[#2096]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2096
[#2086]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2086
[#2084]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2084
[#2083]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2083
[#2079]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2079
[#2073]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2073
[#2072]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/2072
[#1993]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1993
[#1992]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1992
[#1986]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1986
[#1983]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1983
[#1982]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1982
[#1980]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1980
[#1971]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1971
[#1970]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1970
[#1945]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1945
[#1937]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1937
[#1930]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1930
[#1923]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1923
[#1920]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1920
[#1908]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1908
[#1905]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1905
[#1902]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1902
[#1900]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1900
[#1895]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1895
[#1884]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1884
[#1883]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1883
[#1872]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1872
[#1871]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1871
[#1870]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1870
[#1855]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1855
[#1844]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1844
[#1780]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1780
[#1758]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1758
[#1756]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1756
[#1753]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1753
[#1707]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1707
[#1661]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1661
[#1659]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1659
[#1656]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1656
[#1655]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1655
[#1654]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1654
[#1652]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1652
[#1651]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1651
[#1648]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1648
[#1647]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1647
[#1646]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1646
[#1645]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1645
[#1642]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1642
[#1639]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1639
[#1638]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1638
[#1549]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1549
[#1547]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1547
[#1544]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1544
[#1542]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1542
[#1508]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1508
[#1501]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1501
[#1447]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1447
[#1428]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1428
[#1390]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1390
[#1379]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1379
[#1367]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1367
[#1366]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1366
[#1340]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1340
[#1277]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1277
[#1235]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1235
[#1234]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1234
[#1233]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1233
[#1226]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1226
[#1215]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/1215
[#960]: https://github.com/GoogleCloudPlatform/genmedia-creative-studio/pull/960
