# Development & Architecture Guidelines (`GEMINI.md`)

## 1. Mesop Development Practices

### Refactoring and State Management
*   **Dynamic UI Binding:** UI components must never hardcode lists of available models for specific modes. Instead, add helper functions to the respective `config/*_models.py` file (e.g., `get_models_by_mode`) and dynamically generate UI dropdowns based on the model configuration's declared capabilities.
*   **Component Modularity:** Mesop pages can quickly grow to thousands of lines. Proactively refactor UI sections (e.g., `upload_ui`, `controls`, `gallery`) into separate files within a `components/` directory to keep page files tractable.
*   **Event Handler Factories:** When sharing UI components across multiple pages that maintain their own `PageState` classes, use closure factories (e.g., `def get_on_click_handler(state_class): ...`) to generate reusable event handlers. This avoids duplicating state-mutation logic across pages.
*   **Safe Python Refactoring:** When executing large refactors via CLI tools, be extremely cautious with string replacements (`sed` or python scripts) on nested Mesop structures (`with me.box():`). Missing or extra spaces will cause fatal `IndentationError`s. Prefer targeted replacements or abstracting the block into a function first. When using python scripts to modify large configuration lists or Mesop component trees, avoid greedy regex replacements (`re.sub`). Rely on exact string matching or AST manipulation to prevent accidentally corrupting adjacent, structurally identical blocks.

### Component Styling Gotchas
*   **Button Types:** The `me.content_button` component strictly enforces the `type` argument as a literal: `'raised'`, `'flat'`, `'stroked'`, or `'icon'`. Using invalid MD3 concepts like `'tonal'` will cause a Pydantic `ValidationError` and crash the UI block.
*   **Interactive Toggles:** When changing the background of a button dynamically (e.g., to indicate selection), ensure you also dynamically update the `color` property of its children (e.g., `me.theme_var("on-primary") if is_selected else me.theme_var("on-surface")`) so icons and text don't become invisible.
*   **Consistent Workflow Page Layouts:** When designing multi-step generative workflows (like Storyboarder, Veo, or Interior Design), prefer a balanced two-column top row: placing the main story concept or text prompter in a wider left column (e.g., 60% width) and optional reference media uploaders/character setups in a narrower right column (e.g., 40% width). Nested configuration/settings selectors should reside below them inside a collapsible panel.
*   **Two-Column Sidebar Controls (CSS Grid):** In narrow Mesop sidebars (e.g., 400px control panels), lay out two-column `me.select` or `me.input` rows using CSS Grid (`display="grid"`, `grid_template_columns="minmax(0, 1fr) minmax(0, 1fr)"`, `width="100%"`) with `style=me.Style(width="100%", min_width=0)` on each child. Avoid `display="flex"` with `flex_grow=1` for adjacent selects, as Angular Material selects carry a wide `min-width: auto` that overshoots the sidebar box.
*   **`library_chooser_button` Unique `key` Requirement:** `components/library/library_chooser_button.py` tracks which modal is open via a single shared `State.active_chooser_key == key`. Whenever a page renders more than one `library_chooser_button` (e.g., **Choose Base** + **Choose Ref** on `/nano-banana`), every call **must** pass a distinct non-empty `key=...`; otherwise multiple dialogs share `key=""` and the last one in DOM order hijacks selection. Add an AST unit test asserting unique non-empty keys when adding a second chooser to a page.
*   **Divider Styling Constraint:** The `me.divider` component strictly rejects the `style` argument. To apply margins, padding, or custom alignment around a line divider, wrap `me.divider()` inside a styled `me.box`.
*   **Auto-dismissing Snackbars:** Do not leave `state.show_snackbar = True` active indefinitely. Always implement a generator helper function to auto-dismiss snackbars:
    ```python
    def show_snackbar(state: PageState, message: str):
        state.snackbar_message = message
        state.show_snackbar = True
        yield
        time.sleep(3)
        state.show_snackbar = False
        yield
    ```

### SDK Integration Nuances
*   **Model Parameter Probing & `google-genai` Wire Serialization:** The `google-genai` SDK and Vertex AI backend are strict and differ across API surfaces. For example, `types.ImageConfig(image_size="512PX")` fails validation (use `"512"`). Newer Nano Banana models (`3.1-flash`, `2.1`, `3`) use native `types.ThinkingConfig(thinking_level=...)` on `generateContent` and `thinking_level` + `thinking_summaries="auto"` on the Interactions API (`Api-Revision: 2026-05-20`), whereas older Gemini 2.5 models use `thinking_budget`. On `google-genai 2.22.0`, `_gaos` serializers silently strip undeclared fields: `ImageConfig.serialize_model()` strips `"task"` (`"upscale"`, `"svg_layering"`) and `ImageContent` strips `"annotations"` (`image_metadata` `reference_type: "base_image" | "mask"`), so pass `extra_body={"generation_config": ...}` / `extra_body["input"]` whenever those fields are present. Always run a short probe script to verify exact wire payloads before wiring parameters into Mesop UI state.
*   **NB3 Binary Mask Editing Contract (Live-Verified):** Nano Banana 3 binary mask editing (`base_image` + `mask_image`) returns HTTP `400 invalid_request` unless: (1) `base_image` is an opaque 3-channel RGB image with no alpha channel (flatten RGBA/LA/transparent-palette PNGs onto solid white via `ensure_opaque_base_image_png` and apply `ImageOps.exif_transpose`), (2) both `base_image` and strict binary (`#000000`/`#FFFFFF`) PNG `mask_image` share exact dimensions `<= 2048 px` per edge (proportionally downscale base with `LANCZOS` and mask with `NEAREST`), and (3) `response_format` `image_size` is omitted (`Auto (Base)`), `"1K"`, or `"2K"` (`"4K"` is rejected even on `2048×2048` inputs).

### Mesop Serialization Bug (`list[dataclass]` / `__annotations__` crash)
*   **The Problem:** Mesop (`>=0.14.1` / `1.x+`) has a severe bug in its state deserialization logic when running on Python 3.10+. If a `@me.stateclass` contains a field defined as a list of complex objects (e.g., `list[dict]`, `list[MediaItem]`), Mesop will crash with `AttributeError: 'PageState' object has no attribute '__annotations__'` when the frontend attempts to sync state back to the backend.
*   **The Fix:** NEVER store `list[dataclass]` or `list[dict]` directly in a Mesop state class if that state needs to be sent back and forth during interactions. Instead, store the data as a serialized JSON string: `my_items_json: str = "[]"`.
*   **The Pattern:**
    1. During data hydration (e.g., fetching from Firestore), serialize your list to JSON: `state.my_items_json = json.dumps([asdict(i) for i in items], default=str)`.
    2. During the UI render loop, safely unpack it back into python objects before generating your components.
    3. **Warning (Firestore & DatetimeWithNanoseconds):** Watch out for `datetime` and Firestore `DatetimeWithNanoseconds` objects. They serialize to ISO strings cleanly, but standard `json.dumps()` without a default handler will crash with `TypeError: Object of type DatetimeWithNanoseconds is not JSON serializable`. **You MUST always pass `default=str` or a custom date serializer (e.g., `default=json_default_serializer`) to any `json.dumps` call that processes Firestore data or dictionary payloads stored in the Mesop state.**

### Cloud Run Deployment & CSRF
*   **The Problem:** When deploying Mesop to Cloud Run behind a Google Cloud load balancer, the proxy rewrites the `Host` header (often to `127.0.0.1:8080`). Mesop's strict CSRF protection compares the browser's `Origin` header to this internal `Host` header, resulting in a silent `403 Forbidden` block on the `/__ui__` POST endpoint.
*   **The Fix:** `HostAllowlistMiddleware` in `main.py` replaces `Host` with `X-Forwarded-Host` only when that hostname is in `ALLOWED_HOSTS` (Terraform sets it to the deployed domain or the native `run.app` host), and rejects requests for any other host with a 400. **Never** copy `X-Forwarded-Host` into `Host` unconditionally or use `allowed_hosts=["*"]`: the header is client-controlled, so an attacker page could send `X-Forwarded-Host: evil.com` with `Origin: https://evil.com` and pass Mesop's CSRF check. If a new deployment gets 403s on `/__ui__` or 400s on every page, add its public hostname to `ALLOWED_HOSTS`.

### Lit WebComponents Interop
Mesop allows integrating custom Lit WebComponents, but the bridge between JavaScript and Python is highly specific. When creating custom components like `<banana-button>`:
1. **Property Binding:** Declare properties explicitly in your Lit element's `static properties = { ... }`. Mesop dynamically sets these from the `properties={}` dict in the python wrapper.
2. **Event Dispatching (The Mesop Pattern):** Mesop does **not** rely on standard DOM `CustomEvent` string matching. Instead:
   - In Python, map the event string: `events={"myEventName": on_click}`
   - In JS, define a property to receive the generated event ID: `static properties = { myEventName: { type: String } };`
   - In JS, dispatch using Mesop's global class: `this.dispatchEvent(new MesopEvent(this.myEventName, { value: this.myValue }));`
3. **Python Type Hinting & Linter Suppressions (Critical):** In the python wrapper function (e.g. `@me.web_component(...) def my_component():`):
   - The event handler arguments *must* be strictly typed as a callable accepting a `WebEvent` (e.g., `on_click: Callable[[me.WebEvent], object]`). **Do not use `Any` as the return type of the callback** as it triggers linter warnings (`ANN401`); use `object` or `None`. If you type it as `None` or `Any`, Mesop's reflection engine will silently fail to register the listener, and the events will be dropped over the websocket bridge.
   - Omit the return type annotation of the wrapper function and append `# noqa: ANN201`.
   - Add `# noqa: PLR0913` to suppress "too many arguments" warnings, as Mesop component wrappers naturally require many arguments to bind UI properties and event callbacks.
4. **Shadow DOM Icons (`components/svg_icon/svg_icon.js`):** When rendering icons inside Lit Shadow DOM components (`media_tile.js`, `media_detail_viewer.js`), add an inline `<svg>` case in `components/svg_icon/svg_icon.js` rather than relying solely on the Material Symbols font fallback, which may not pierce Shadow DOM reliably.

### 🚨 The `git restore` Trap (Data Loss)
When performing iterative, multi-step refactoring in a single session without intermediate commits, **do not use `git restore <file>` or `git checkout -- <file>`** to recover from a botched regex or Python script edit.
*   **Why:** `git restore` resets the file to the last *commit*, wiping out all uncommitted progress made earlier in the session (such as adding new variables to a `@me.stateclass` or importing new modules), which causes runtime `AttributeError` crashes.
*   **The Solution:**
    1. Always run `cp file.py file.py.bak` *before* executing a risky string replacement script. If it fails, restore from the local backup: `mv file.py.bak file.py`.
    2. Alternatively, use `git add file.py` to stage known-good intermediate states, allowing you to `git checkout -- file.py` safely back to the *index* rather than the last commit.

---

## 2. Go Modules & CI Environments

### `golangci-lint` in `go.work` Monorepos
When configuring `golangci-lint` to run in a CI environment (like GitHub Actions) across a multi-module `go.work` repository that uses local `replace` directives (e.g., `replace github.com/.../mcp-common => ../mcp-common`), do **not** use the official `golangci/golangci-lint-action` at the root. The GitHub runner filesystem boundaries will cause the Go typechecker to fail with `context loading failed: no go files to analyze`.

Instead, you MUST:
1. Physically delete `go.work` and `go.work.sum` in the CI pipeline before linting so Go treats the modules as fully isolated.
2. Manually install `golangci-lint` via curl.
3. Run the linter in a bash loop, explicitly changing directories into each submodule (`cd $dir && golangci-lint run ./...`).

### CI Verification Scripts (`mcptools`)
If a Go application initializes network-dependent clients (like Google Cloud `genai.NewClient` or `texttospeech.NewClient`) on startup, it will hang indefinitely inside headless CI runners that lack ADC (Application Default Credentials). To allow tools like `mcptools` to verify the STDIO handshake in CI, you MUST make global client initialization non-fatal during `main()` and defer the strict credential check until the client is actually invoked inside the tool handler.

### Monorepo Dependency Synchronization & Isolated CI
When a shared internal library (e.g., `experiments/mcp-genmedia/mcp-genmedia-go/mcp-common`) is updated in a multi-module repository, all dependent submodules must have their dependencies synchronized.
Even if local development runs successfully using `go.work`, CI pipelines isolate modules by deleting `go.work` and running `go mod tidy` + `git diff --exit-code -- go.mod go.sum` + `golangci-lint run --config ../.golangci.yml ./...` within each module directory individually.
Therefore:
1. **Always run `go mod tidy` with `GOWORK=off`** across all 10 `mcp-*-go` submodules (never `go work sync`, which pushes workspace indirect versions into unrelated modules and fails the isolated CI tidiness gate):
   ```bash
   for d in mcp-*; do (cd "$d" && GOWORK=off go mod tidy && GOWORK=off go mod verify); done
   ```
2. **Tidy Standalone Go Modules (`standalone-go-modules.yml`):** In addition to `experiments/mcp-genmedia/mcp-genmedia-go/mcp-*-go`, CI runs isolated `go mod tidy` and `golangci-lint` gates on 3 standalone Go modules (`experiments/genmedia-collection-manager`, `experiments/run-veo-run/server`, and `experiments/mcp-genmedia/sample-agents/genkit-go`). When consolidating or repairing Renovate Go PRs, run `GOWORK=off go mod tidy && GOWORK=off go mod verify` in each of these directories as well.
3. **Pin `mcp-common` to `v0.0.0` (never a commit pseudo-version):** Every sibling `mcp-*-go/go.mod` must require `github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common v0.0.0` paired with `replace ... => ../mcp-common`. Do not commit a `v0.0.0-<timestamp>-<sha>` pseudo-version, as Renovate treats it as a git digest and opens a `fix(deps)` PR after every commit on `main`.
4. **Watch out for the `.gitignore` `**/mcp-*-go/mcp-*-go` rule:** Because `.gitignore` ignores compiled server binaries whose names match their directory names (`mcp-*-go`), gitignore-aware searchers (`rg` / `ripgrep`) silently skip `experiments/mcp-genmedia/mcp-genmedia-go/mcp-*-go/` unless `--no-ignore` is passed (or use `git grep`), and staging files in those directories requires `git add -f`. When using `git add -f` inside `mcp-*-go/`, always delete compiled binaries first (`rm -f mcp-*-go/mcp-*-go`) or scope `git add -f` to source files (`*.go`, `go.mod`, `go.sum`) so 50+ MB compiled binaries created by `go build ./...` are never staged.

---

## 3. Linting and Code Quality

### Selective Linting & Mesop Import Protection
*   **Targeted Execution Only:** Never run `ruff format .` or `ruff check --fix .` globally on the project root. Always run `ruff format path/to/file.py` and `ruff check --fix path/to/file.py` **only on the specific files you have modified**.
*   **Preserving Load-Bearing Imports (`# noqa: F401`):** In Mesop applications (`main.py`, `pages/*`, `config/*`, `__init__.py`), imports are often required for `@me.page` route registration or variable re-exporting even when not referenced directly. Always preserve these imports by appending `# noqa: F401` and verify via `git diff` before committing that no route or config imports were stripped.
*   **Top-Level Imports (`PLC0415`):** In Mesop page files and event generators, declare standard library and project imports (such as `json`, `uuid`, or utility functions) at the top of the file rather than locally inside event handler functions to satisfy Ruff's `PLC0415` rule.

### Transitive Dependency Awareness
*   **OpenSSL Errors:** If you encounter `ModuleNotFoundError: No module named 'OpenSSL'`, this indicates that `pyOpenSSL` (a common transitive dependency for secure transport in Google SDKs and `google-auth`) is missing. Add `pyOpenSSL` to `pyproject.toml` and run `uv sync` to resolve the issue.

---

## 4. Dependency and Version Management

*   **Version Bumping:** When updating the Core application version number in `pyproject.toml`, you **MUST** also update the hardcoded `VERSION` fallback string in `config/default.py` (e.g., `VERSION: str = "1.13.1"`). This fallback is critical for local development environments where the package is not installed as an editable module via `uv`, which causes `importlib.metadata` to fail.
*   **Changelog Curation (`changelog-manager`):** When bumping the Core application version or cutting a release/recap, curate and update both `CHANGELOG.md` and `docs-site/src/content/docs/core/changelog.md` using the `changelog-manager` skill (Keep a Changelog v1.1.0 + Common Changelog format).

---

## 5. Documentation & Starlight Workflows

The project uses Starlight (Astro) in `docs-site/` as its primary documentation site, alongside mirrored root-level Markdown files.

### Modifying Starlight & Mirrored Documentation
*   **Target Directory:** All Starlight markdown files reside in `docs-site/src/content/docs/`.
*   **Mirrored Documentation Files (Crucial):** Certain key documentation files exist at both the root level and within `docs-site/`. When updating one, you MUST update its twin in tandem to prevent documentation drift:
    *   `README.md` ↔ `docs-site/src/content/docs/core/index.md` (Primary landing page and featureset list)
    *   `CHANGELOG.md` ↔ `docs-site/src/content/docs/core/changelog.md` (Core application release history)
    *   `environment_variables.md` ↔ `docs-site/src/content/docs/core/installation/environment_variables.md`
    *   `FAQ.md` ↔ `docs-site/src/content/docs/core/FAQ.md`
    *   `developers_guide.md` ↔ `docs-site/src/content/docs/core/developers_guide.md`
*   **Feature Hierarchy & Usage:** When adding a new model, workflow, or capability, ensure it is added to the featureset list in both `README.md` / `core/index.md` and detailed under the appropriate section in `docs-site/src/content/docs/core/usage.md` (or dedicated architecture pages under `docs-site/src/content/docs/core/`).
*   **Frontmatter & Sidebar:** Every markdown file within `docs-site/src/content/docs/` MUST have YAML frontmatter with a `title` attribute. If you add a new page or section, update `docs-site/astro.config.mjs` to include the new `slug` in the sidebar configuration.
*   **Relative Paths & Local Preview:** Use correct paths based on the file's location in `docs-site/`. Run `npm run dev` inside `docs-site/` to preview changes locally (restart the dev server to clear the Vite cache if frontmatter schemas or assets change).

### The "Minimal Stub" Pattern for Experiment READMEs
When fully documenting an experiment or module, place the detailed content (architecture, tutorials, guides) into `docs-site/src/content/docs/`. Keep the source `README.md` file (e.g., `experiments/my-app/README.md`) as a "Minimal Stub" with basic local setup instructions and a prominent link pointing developers to the centralized Starlight documentation site.

### Diagrams & Lightbox Conventions in Starlight
*   **Theme-Aware Lustrous Graphviz Diagrams (`<picture>`):** Store Graphviz `.dot` source files in `docs/diagrams/` (or `docs-site/src/content/docs/core/assets/diagrams/`) and render both light (`-light.webp`) and dark (`-dark.webp`) variants via `../graphviz-style/theme/lustrous.gvpr`. Embed them in Starlight pages using `<picture>` with `<source media="(prefers-color-scheme: dark)" srcset="/genmedia-creative-studio/images/..." />` (or relative asset imports).
*   **Centered Native `<dialog>` Lightbox:** Starlight's global CSS reset sets `margin: 0` on elements, which breaks native `<dialog>.showModal()` viewport centering unless `position: fixed; inset: 0; margin: auto;` is explicitly applied to the `<dialog>` element in `docs-site/src/components/Head.astro` and `docs-site/src/styles/custom.css`.

### Integrating External Agent Skills
When importing, copying, or adding a new Agent Skill to the repository:
1.  **Verify Structure:** Ensure the skill folder has a conforming `SKILL.md` file with YAML frontmatter at its root.
2.  **Metadata Extraction:** Read the `SKILL.md` file to extract the `name`, `description`, and other relevant attributes from its YAML frontmatter.
3.  **Synchronize READMEs:** Dynamically and consistently update both the main workspace `README.md` (or component-level README) and the skills directory `README.md` with the extracted skill name and description to ensure discoverability.
4.  **Issue Tracking:** Log the skill addition in the beads (`bd`) issue tracker by creating, claiming, and closing a dedicated issue for the work.
