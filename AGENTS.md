# Agent Guidelines for GenMedia Creative Studio

Guidelines for AI agents working on `GoogleCloudPlatform/genmedia-creative-studio` (formerly `vertex-ai-creative-studio`). Deep Mesop/Starlight/Go patterns also live in `GEMINI.md` and `docs/repo-management/`.

## Scope & Naming

- **Core vs. Experiments:** When refactoring the Core Mesop app, do not modify unrelated code in `experiments/`; leave an inline `# TODO:` or `// TODO:` if a global change (e.g., model deprecation) affects an unmaintained experiment. Modify and test `experiments/mcp-genmedia` or standalone Go modules (`experiments/genmedia-collection-manager`, `experiments/run-veo-run/server`, `experiments/mcp-genmedia/sample-agents/genkit-go`) directly when targeted by a task, Renovate PR, or CI gate.
- **Experiment Soft-Archive Lifecycle:** Retire unmaintained or deprecated `experiments/` via the 3-phase lifecycle in [`docs/repo-management/experiment-archive-lifecycle.md`](docs/repo-management/experiment-archive-lifecycle.md) (Phase 1 owner check-in issue → Phase 2 `git mv` to `archive/<name>/`, delete lockfiles, rename manifests to `*.archived`, clean `CODEOWNERS`/CI, log in `#2244` → Phase 3 90-day removal review). Use annotated `archive/<branch>-YYYY-MM` tags for divergent unmerged branches.
- **Canonical Module Path:** Always use `github.com/GoogleCloudPlatform/genmedia-creative-studio/...` for Go modules and imports (never `vertex-ai-creative-studio`).

## Core App Conventions

- **Styling & State:** Reuse shared styles in `components/styles.py` (keep one-off styles local). Keep global state in `state/state.py` and page-specific state in `state/<feature>_state.py` or co-located with `@me.page`. When a page mounts more than one `library_chooser_button`, pass a unique non-empty `key=` to each (default `key=""` causes overlapping dialogs).
- **Storage, Config & Metadata:** Upload media via `store_to_gcs` (`common/storage.py`); define app settings/feature flags in `config/default.py` (`cfg = Default()`); persist asset records via `MediaItem` + `add_media_item_to_firestore` (`common/metadata.py`). Whenever adding a field to `MediaItem`, hydrate it in **both** `_create_media_item_from_dict` and `get_media_for_page_optimized`.
- **Errors:** Surface media generation errors via `GenerationError` (`common/error_handling.py`) in UI dialogs/snackbars and log full context server-side.
- **Adding a Model Capability:** Wire `models/<name>.py`, `components/<name>/`, `pages/<name>.py` (with `page_scaffold`), `state/<name>_state.py`, `config/default.py`, and `config/navigation.json`.
- **Adding/Updating an Omni Model:** Touch all of: (1) Core app (`config/omni_models.py`, `config/default.py` `DEFAULT_OMNI_MODEL_NAME`/`OMNI_MODEL_ID`, `models/omni.py`, `pages/omni.py`, `test/test_omni.py`); (2) Docs (`docs-site/src/content/docs/core/installation/environment_variables.md`, `foundation-models/{gemini-omni,index}.md`, `core/usage.md`, and `foundation-gemini-omni.dot` light/dark `.webp`); (3) Separate PR for `experiments/` (`mcp-common/models.go`, `mcp-omni-go`, `mcp-gemini-go`, `experiments/veo-variations`). Probe first with `scripts/spikes/omni_probe.py` / `omni_sweep.py` (a 404 on publisher metadata does not mean the Interactions API is unreachable).
- **Diagrams:** Render from `docs-site/src/content/docs/core/assets/diagrams/` with `make -B THEME=<abs-path>/graphviz-style/theme/lustrous.gvpr <name>-light.webp <name>-dark.webp` (the default relative `THEME` fails across checkout layouts; avoid `newrank = true` on LR clustered subgraphs).

## Security, Deploy APIs & OSCAL Compliance

- **Server-Side Authz (`common/authz.py`):** `authorize_read` is **owner-only by default**. Only `common.metadata.get_media_item_by_id` passes `allow_shared=config.SHARED_LIBRARY` (default `True`). Never pass `allow_shared` on write paths or load-by-id reads in `pages/interior_design_v2.py` and `pages/object_rotation.py`. Application-level RBAC and Shared Library admin governance are tracked in `bd` (`gmcs-zed` epic & `gmcs-puc`); do not invent ad-hoc switches.
- **CSP, `/media` Sandboxing & Multi-Artifact SVGs:** Mesop's WSGI layer sets its own restrictive nonce-only `Content-Security-Policy` on UI pages (which blocks `cdn.jsdelivr.net`/`esm.sh` Lit components), so `add_global_csp` in `main.py` must keep overriding Mesop's default CSP and preserve **only** `SVG_SANDBOX_CSP` (`default-src 'none'; sandbox`, set via `common/http_security.py::build_media_proxy_headers` with `X-Content-Type-Options: nosniff` and `Content-Disposition: attachment` for SVG/XML/HTML). Keep raster previews in `MediaItem.gcs_uris` and store `.svg` files on `MediaItem.svg_uri`; never render `.svg` via `<img>` or pass `.svg` URIs to raster-only actions (`Edit`, `Mask Edit`, `Veo`, `Omni`).
- **3-Way Required GCP APIs Parity:** Keep `deploy/scripts/apis.txt`, `activate_apis` in `deploy/terraform/modules/project-services/variables.tf`, and `gcp-api` props in `compliance/oscal/component-definition.json` strictly identical whenever adding/removing a Google Cloud client library (enforced by `deploy.sh`, `Terraform Compliance CI`, and `OSCAL Compliance Validation CI`).
- **OSCAL Component Definition & Drift Gates:** When changing security middleware, env vars, Checkov policies (`deploy/terraform/policies/`, `.checkov.yaml`), or RAI/model-registry paths (`config/*_models.py`, `config/virtual_model_options.json`, `services/c2pa_service.py`), update `compliance/oscal/component-definition.json` (NIST SP 800-53 Rev 5 + `https://nist.gov/ai-rmf` props) and run `pytest test/test_oscal_compliance.py test/test_oscal_assessment_results.py`. Keep OSCAL scripts/tests (`scripts/oscal/generate_assessment_results.py`, `test/test_oscal_*.py`) zero-extra-dependency (stdlib + `pytest`; root `pyproject.toml` has no `pyyaml`).

## Testing & Code Quality

- **Pytest & Config Mocking:** Mock external APIs with `pytest`. `Default` (`config/default.py`) is a `@dataclass` whose defaults bind at class creation: assert via `Default.__dataclass_fields__[name].default` and patch `cfg` as a callable (`lambda: SimpleNamespace(...)`). Tests asserting owner-only library reads must explicitly `monkeypatch.setattr(md.config, "SHARED_LIBRARY", False)`.
- **Whole-File Runs & Fail-Fast:** When editing a test file, run the entire file and remove/update stale tests whose UI handlers changed. Always chain verification commands with `set -e` (never hide a failing `pytest` exit code behind `| tail`) and never push after a failed test.
- **`google-genai` SDK & Interactions Gotchas:** `genai.Client(http_options={"timeout": ...})` is in **milliseconds** (`600` = 0.6s), while Interactions `create(timeout=...)` is in **seconds**. On `google-genai 2.22.0`, `_gaos` serializers silently strip undeclared keys: `ImageConfig` strips `"task"` (`"upscale"`, `"svg_layering"`) and `ImageContent` strips `"annotations"` (`image_metadata` `reference_type: "base_image" | "mask"`). Pass `extra_body={"generation_config": ...}` / `extra_body["input"]` (merging when both apply) and cover wire payloads with a `_gaos` unit test. NB3 binary mask editing strictly requires an opaque RGB base image (`ensure_opaque_base_image_png`), max `2048 px` per edge, and `image_size` in omitted/`1K`/`2K` (`4K` returns HTTP 400). When migrating Go or Python callers onto newer Gemini 3.x/4.x models with `ResponseMIMEType: "application/json"`, skip `part.Thought` / `part.thought` parts before concatenating text and verify with a 1-call live Vertex `global` spike.
- **Targeted `ruff` & Bytecode Hygiene:** Run `ruff format --diff <file>` and `ruff check <file>` **only on modified files** (never globally on `.`, which can strip load-bearing Mesop `@me.page` imports or reformat untouched hunks). Set `PYTHONDONTWRITEBYTECODE=1` for ad-hoc Python inside the repo so `__pycache__/*.pyc` is never staged.
- **macOS Local `uv` / Venv Workaround:** Pass `--no-config` to local `uv`/`uvx` commands if `~/.config/uv/uv.toml` routes to a corp proxy. Because `watchdog==6.0.0` fails linking on macOS and leaves an ignored `.venv/`, build a scratch venv outside the repo installing `requirements.txt` minus `watchdog` + a prebuilt `watchdog>=7` wheel, `--override` `pillow>=13.0.0`, `pytest`, and `ruff`, then run `PYTHONDONTWRITEBYTECODE=1 <venv>/bin/python -m pytest ... -p no:cacheprovider`.

## GitHub Actions, PRs & Releases

- **Workflow Security Gates:** Pin every `uses:` action in `.github/workflows/*.yml` to a full 40-char SHA + version comment (`check_action_pins.py`). Never use `secrets: inherit` in reusable workflow callers (`zizmor`).
- **Gemini CLI Workflows (`run-gemini-cli`):** Never route untrusted issue/PR text to `review`/`invoke`; use nested `"tools": {"core": [...]}` (never empty `[]`, never legacy `"coreTools"`, never shell/glob/list/search tools); keep `includeTools` and `mcp_github_*` entries in `tools.core` identical; canary on a visible side effect; never self-approve `gemini-invoke`. Full runbook: [`docs/repo-management/gemini-cli-workflows.md`](docs/repo-management/gemini-cli-workflows.md).
- **Fork vs. Upstream & Merging:** `origin` is `ghchinoy/genmedia-creative-studio`; `upstream` is `GoogleCloudPlatform/genmedia-creative-studio`. Always pass `-R GoogleCloudPlatform/genmedia-creative-studio` to `gh`, sync `main` via `git fetch upstream --prune && git merge --ff-only upstream/main && git push origin main` (omit `--tags`), and verify remotes (`git remote -v`) before pushing. PRs modifying `.github/workflows/*` cannot merge via `gh pr merge` without the `workflow` OAuth scope — have the maintainer merge those in the GitHub UI. Merge `release-please` PRs via `gh pr merge <id> -R GoogleCloudPlatform/genmedia-creative-studio --admin --squash --delete-branch`.
- **Rebasing & Core Version Bumps:** Rebase stacked PRs onto squash-merged bases with `git rebase --onto main <old-base> <child>`. When resolving `config/default.py` version conflicts, re-apply **only** the `VERSION` line (never `git checkout --ours/--theirs` wholesale), verify `git diff main -- <file>`, and run `uv lock && uv lock --check`. Deploy-only, Terraform-only, compliance-only, and docs-only PRs do **not** bump the Core App version. For Core release PRs, predict PR `#N` (`gh api 'repos/GoogleCloudPlatform/genmedia-creative-studio/issues?state=all&per_page=1' --jq '.[0].number'` + 1) and backfill the merged commit link in both `CHANGELOG.md` and `docs-site/src/content/docs/core/changelog.md`.
- **Force-Push by URL, Worktrees & Sandbox:** Without a tracking ref, read the remote SHA via `git ls-remote` and pass `--force-with-lease=refs/heads/<branch>:<sha>`. When local `main` carries unrelated uncommitted WIP, build PRs in an ephemeral scratch worktree (`git worktree add <scratch>/wt-<name> upstream/main`, removed after push) instead of stashing/switching in place. Run `git push`/`fetch`, `gh`, `bd`, `uv`/`uvx`, and live Vertex checks outside the sandbox; use `edit_file`/`write_file` for `.github/workflows/*`.

## Repo-Specific Beads (`bd`) Rules

- **Shared Dolt Server (`gmcs`) & Canonical Remote:** `.beads/issues.jsonl` is gitignored on `main`; beads sync via `upstream`'s `refs/dolt/data` (`bd dolt remote list` should point `origin` to `git+ssh://git@github.com/GoogleCloudPlatform/genmedia-creative-studio.git`, not a personal fork, to avoid split-brain histories; revert any `# remote:` comment lines `bd dolt remote add` appends to `.beads/config.yaml`). On fresh clones (`database "gmcs" not found`), run `bd bootstrap --yes` outside the sandbox. Set `git config beads.role maintainer` (upstream write access) or `contributor` (external forks).
- **Dirty `events` Table, Stale SSH Agent & Sequential Writes:** Run `bd` mutations (`update`/`close`) and `bd dolt push` **sequentially** (never in parallel). Before `bd dolt pull`, commit any dirty `events` table working set (`bd sql "CALL DOLT_COMMIT('-a', '-m', 'chore(bd): commit events working set')"`) to avoid `Error 1105 (HY000): cannot merge with uncommitted changes`. A sandbox `Dolt server unreachable` error means retry outside the sandbox, not `bd dolt start`; however, if `bd dolt push`/`pull` fails with `git@github.com: Permission denied (publickey)` while `ssh-add -l` succeeds in your shell, the background `dolt sql-server` is holding a dead per-tab `SSH_AUTH_SOCK` — restart it via `bd dolt stop && bd dolt start` from an active shell.

<!-- BEGIN BEADS INTEGRATION v:1 profile:minimal hash:ca08a54f -->
## Beads Issue Tracker

This project uses **bd (beads)** for issue tracking. Run `bd prime` to see full workflow context and commands.

### Quick Reference

```bash
bd ready              # Find available work
bd show <id>          # View issue details
bd update <id> --claim  # Claim work
bd close <id>         # Complete work
```

### Rules

- Use `bd` for ALL task tracking — do NOT use TodoWrite, TaskCreate, or markdown TODO lists
- Run `bd prime` for detailed command reference and session close protocol
- Use `bd remember` for persistent knowledge — do NOT use MEMORY.md files

## Session Completion

**When ending a work session**, you MUST complete ALL steps below. Work is NOT complete until `git push` succeeds.

**MANDATORY WORKFLOW:**

1. **File issues for remaining work** - Create issues for anything that needs follow-up
2. **Run quality gates** (if code changed) - Tests, linters, builds
3. **Update issue status** - Close finished work, update in-progress items
4. **PUSH TO REMOTE** - This is MANDATORY when shipping changes:
   ```bash
   # Feature branch PR workflow (main on upstream is branch-protected):
   git push -u origin <feature-branch>
   bd dolt push
   # After PR merges into upstream (GoogleCloudPlatform/genmedia-creative-studio):
   git checkout main
   git fetch upstream --prune && git merge --ff-only upstream/main && git push origin main
   git status -sb  # MUST show "## main...upstream/main" with no ahead/behind
   ```
5. **Clean up** - Clear stashes, prune remote branches
6. **Verify** - All changes committed AND pushed
7. **Hand off** - Provide context for next session

**CRITICAL RULES:**
- Work is NOT complete until `git push` succeeds
- NEVER stop before pushing - that leaves work stranded locally
- NEVER say "ready to push when you are" - YOU must push
- If push fails, resolve and retry until it succeeds
- **SSH PASSPHRASE**: If a `git push` command hangs or fails asking for an SSH passphrase, ABORT the automated push attempt and explicitly instruct the user to execute the push manually.
<!-- END BEADS INTEGRATION -->
