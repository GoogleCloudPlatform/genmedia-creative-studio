# GitHub Automation Agents (`run-gemini-cli` Workflows)

> **Purpose:** operational architecture, maintainer commands, and non-negotiable security invariants for the GitHub Actions workflows powered by `google-github-actions/run-gemini-cli`.

## Overview & Router-Worker Architecture

This repository uses **Google's Gemini CLI** (`google-github-actions/run-gemini-cli`) in a Router-Worker GitHub Actions topology to assist with PR reviews, issue triage, and maintainer Q&A:

1. **Dispatch Router (`.github/workflows/gemini-dispatch.yml`):** Listens for issue, PR, and comment events, validates caller permissions, and routes requests to the appropriate worker.
2. **Worker Workflows:**
   - **Code Reviewer (`.github/workflows/gemini-review.yml`):** Reviews PR diffs for bugs, security issues, and style improvements, posting review comments directly on the PR (complements, never replaces, human review).
   - **Issue Triage (`.github/workflows/gemini-triage.yml`, `.github/workflows/gemini-scheduled-triage.yml`):** Analyzes newly opened issues and applies relevant labels (`bug`, `enhancement`, `question`).
   - **General Invoke (`.github/workflows/gemini-invoke.yml`):** Answers maintainer questions or executes scoped read-only repository tasks inside the `gemini-invoke` GitHub environment (requires maintainer reviewer approval).

### Maintainer Commands

Project maintainers (Owners, Members, Collaborators) can invoke the agents in issue or PR comments:

| Command | Description |
| :--- | :--- |
| `@gemini-cli /review` | Triggers a full code review on the current Pull Request. |
| `@gemini-cli /triage` | Triggers label analysis on the current Issue or PR. |
| `@gemini-cli [question]` | Asks the agent a question about the codebase (e.g., `@gemini-cli Explain how the authentication flow works.`). |

Commands are restricted to project maintainers to prevent abuse and control costs.

---

## Security Invariants (Non-Negotiable)

### 1. Never Route Untrusted-Author Text to Privileged Workflows

- `gemini-dispatch.yml` gates `issues: opened/reopened` to `OWNER`/`MEMBER`/`COLLABORATOR` so outside spam/prompt-injection bursts cannot trigger per-issue WIF/Vertex runs or public bot acknowledgement comments (`Acknowledge request` and `fallthrough` failure comments are also gated on `trusted == 'true' || github.event_name == 'pull_request'`).
- Outside/community issues are triaged automatically in hourly batches (up to 20 issues per call, zero ack comments) by `.github/workflows/gemini-scheduled-triage.yml`, which validates every returned `issue_number` against `allowed_issue_numbers` and every label against `AVAILABLE_LABELS` before calling `setLabels`.
- As defense in depth, issue/PR text from authors who are not `OWNER`/`MEMBER`/`COLLABORATOR` **must only ever reach `gemini-triage`** (no GitHub write token, no cloud credentials) and **must never select `review` or `invoke`**, even via an `@gemini-cli` prefix.
- Keep the `AUTHOR_ASSOCIATION` / `trusted` check in `Extract command` and the `trusted == 'true'` gate on the `invoke` job. *(Historical context: an outside account exploited the old ordering in September 2026 via issues #1876, #1879, and #1880; a December 2026 prompt-injection burst across #2281–#2286 was blocked by these invariants and motivated moving untrusted issue triage to the hourly batch workflow.)*
- Remember that a maintainer's `@gemini-cli` comment on an outsider's issue still feeds that outsider's text to the agent — keep `invoke` credentials strictly minimal.

### 2. Nested `tools.core` Schema & Zero Shell Tools

- Restrict built-in tools in `run-gemini-cli` `settings` using the nested schema `"tools": {"core": [...]}` alongside `"experimental": {"enableAgents": false}`.
  - The legacy flat `"coreTools"` key is **ignored** by Gemini CLI `0.66.0`, silently leaving shell tools unrestricted.
  - **Never** set an empty `"core": []`: Gemini CLI `0.66.0` then sends an empty tool declaration and Vertex returns HTTP 400 (note that scheduled triage skips the Gemini step when there are no untriaged issues, hiding this regression until the next untriaged issue arrives).
- **Never allow shell tools (including `run_shell_command(echo)` or `printenv`) in any job processing untrusted issue/PR text:**
  - The action injects `GEMINI_API_KEY`/`GOOGLE_API_KEY` into the step env, and shell parameter expansion (`echo "${GEMINI_API_KEY:0:5}"`, `${VAR//a/ a}`) can reshape a secret so GitHub's log masking misses it.
  - Untrusted triage jobs (`gemini-triage.yml`, `gemini-scheduled-triage.yml`) use `"core": ["read_file"]` with `"exclude": ["web_fetch", "google_web_search"]` and receive inputs inlined in the prompt (not via env vars + `printenv`). Because `google-github-actions/auth` writes a randomly named `gha-creds-*.json` into the workspace alongside `gemini-artifacts/`, `read_file` stays safe only while that filename remains unguessable: **never** add shell, glob, list, or search tools to triage jobs, and **never** check the repository out in them. `gemini-scheduled-triage.yml` also uses randomized `GITHUB_OUTPUT` heredoc delimiters (`EOF_$(openssl rand -hex 16)`) for untrusted issue and LLM stdout payloads.
  - `invoke` and `review` also allow **no shell tools**, **no local repository checkout**, and **no local `read_file`**: both allow only explicit `mcp_github_*` tools (including `mcp_github_get_file_contents` for read-only repository context) plus `"exclude": ["web_fetch", "google_web_search"]`, and receive request context inlined in an `## Input Data` prompt section. Removing `actions/checkout` + `read_file` from `review` eliminates both `.git/config` credential exposure on fork-PR reviews and untrusted `.gemini/` workspace loading (`G10`). (`invoke` also omits unused `create_branch`/`create_or_update_file`/`create_pull_request` tools to match its `contents: read` token scope.)
- The CLI version is pinned via `vars.GEMINI_CLI_VERSION || '0.66.0'` across every Gemini workflow; bump deliberately and re-test.

### 3. `tools.core` Also Gates MCP Tools & Container Hardening

- In Gemini CLI `0.66.0`, any non-empty `tools.core` adds a catch-all deny below the allowlist, so every MCP tool omitted from `tools.core` as `mcp_<server>_<tool>` (e.g., `mcp_github_add_issue_comment`) is **silently denied** (the run completes green but posts nothing).
- Keep `includeTools` and the `mcp_github_*` entries in `tools.core` strictly identical.
- The GitHub MCP server image is pinned by version tag **and** SHA256 digest (`ghcr.io/github/github-mcp-server:v2.1.0@sha256:...`) and launched with `--read-only --cap-drop=ALL --security-opt=no-new-privileges`. Tool names change between releases (e.g., `get_issue` → `issue_read`, `get_pull_request*` → `pull_request_read`, review tools → `pull_request_review_write`), so always re-verify names against the new tag's tool list when bumping.
- `gemini-dispatch.yml` and `gemini-scheduled-triage.yml` guard jobs with `github.repository == 'GoogleCloudPlatform/genmedia-creative-studio'` so forks do not trigger failing hourly triage or dispatch runs.

### 4. Explicit Secrets (`zizmor`) & Action Pinning (`check_action_pins`)

- Never use `secrets: inherit` in `gemini-dispatch.yml` or other reusable workflow callers (`zizmor` fails with `secrets-inherit`); pass explicit secrets matching the callee's `on.workflow_call.secrets` block (`GEMINI_API_KEY`, `GOOGLE_API_KEY`, `APP_PRIVATE_KEY`).
- Pin every `uses:` reference in `.github/workflows/*.yml` to a full 40-character commit SHA with a trailing version comment.

---

## Testing & Canary Procedure

- **Canary every workflow on a visible side effect:** After changing `settings`, `tools.core`, or MCP config, run each affected workflow once and confirm a visible outcome (a comment, a review, or a label). A green run that posts nothing is a silent failure; note `triage` and `scheduled-triage` skip the Gemini step when there is no work.
- **Dispatch routing limits:**
  - Comments must **start** with `@gemini-cli` (`Hi @gemini-cli ...` is ignored).
  - `gemini-dispatch.yml` skips PRs opened from forks; test `review` with an `@gemini-cli /review` comment on the PR.
  - Manual `workflow_dispatch` carries no issue/PR payload: only `triage` honors its `issue_number` input; `invoke` and `review` receive empty context.
- **`gemini-invoke` approval belongs strictly to the maintainer:** Each `invoke` run pauses for the `gemini-invoke` environment's required reviewer. Agents must ask the maintainer to approve it (web UI or `gh api` under their own session) and must never approve it on their behalf.
