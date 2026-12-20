# Experiment Soft-Archive Lifecycle

> **Purpose:** define the repeatable, zero-surprise process for retiring unmaintained or
> deprecated experiments under `experiments/` without losing git history, breaking external
> links overnight, or letting dependency scanners alert on dead lockfiles.

## Why a Three-Phase Lifecycle?

Standalone experiments in `experiments/` move fast when created, then age unevenly:

- Underlying Vertex AI models get deprecated or retired (for example, Imagen 3/4 and
  `virtual-try-on-001`).
- Unmaintained lockfiles (`uv.lock`, `go.sum`, `package-lock.json`, `requirements.txt`) keep
  attracting Dependabot and Renovate PRs long after human development stops.
- Deleting a folder outright breaks blog links and hides reference patterns too abruptly, while
  leaving it live in `experiments/` suggests active support and adds maintenance drag.

The repository follows the three-phase lifecycle established for `arena`
(`#1803` -> `#1858` -> `#2072`) and `babel` (`#2244`).

---

## Phase 1: Owner Check-In & Notice

Before moving any experiment:

1. **Identify the individual POC** in `.github/CODEOWNERS` (avoid relying solely on the team
   fallback `@GoogleCloudPlatform/google-cloud-aaie`).
2. **Open or update a GitHub issue** assigned to the individual owner with:
   - Concrete evidence (deprecated/preview model IDs, legacy SDK imports, bot-vs-human commit
     ratio, or superseding Core App capability).
   - Clear options: **port/maintain** (noting any live API spike needed) vs. **soft-archive**.
   - A concrete cutoff date (for example, `January 1, 2027` or ahead of a scheduled model
     retirement date).

If an experiment has zero manifest churn and backs a published external blog post, keeping it
in place with a light refresh may be preferable to archiving.

---

## Phase 2: Soft-Archive (`experiments/<name>` -> `archive/<name>`)

Once the owner agrees (or the notice date passes without a revival plan), open a PR that:

1. **Moves the directory with history intact:**
   ```bash
   git mv experiments/<name> archive/<name>
   ```
2. **Neutralizes manifests so dependency scanners stay silent:**
   - Delete derived lockfiles: `uv.lock`, `go.sum`, `package-lock.json`, `pnpm-lock.yaml`.
   - Rename primary manifests and container definitions with a `.archived` suffix so GitHub's
     Dependency Graph and Dependabot stop alerting while keeping dependencies human-readable:
     `pyproject.toml.archived`, `requirements.txt.archived`, `go.mod.archived`,
     `package.json.archived`, `Dockerfile.archived`.
   - Confirm `archive/**` remains excluded in `renovate.json`, `.dockerignore`, and
     `.gcloudignore` (enforced by `test/test_build_context_ignores.py`).
3. **Updates documentation and ownership metadata:**
   - Add a past-tense archival banner at the top of `archive/<name>/README.md` (linking to the
     superseding Core feature or migration issue).
   - Update or banner the corresponding Starlight page under `docs-site/src/content/docs/` and
     `docs-site/src/content/docs/experiments/overview.md`.
   - Remove stale entries from `.github/CODEOWNERS` and any `.github/workflows/*.yml` CI gates.
4. **Records the 90-day review date:**
   - Add a row to the tracking table in umbrella issue `#2244` with the archive date, reason,
     and a **Phase 3 Removal Review** date 90 days out.

---

## Phase 3: Removal Review (90+ Days Later)

On or after the 90-day review date listed in `#2244`:

1. Confirm no revival request or migration PR has been opened.
2. Either remove `archive/<name>/` in a clean Phase 3 deletion PR (matching `#2072`) or
   explicitly mark it as a retained historical artifact (with all manifests already neutralized).
3. Update the `#2244` tracking table.

---

## Alternative: Archiving Divergent Unmerged Branches via Annotated Git Tags

For long-lived, unmerged historical branches (such as a superseded architectural refactor that
never landed on `main`), use an **annotated tag** instead of keeping a stale branch open:

```bash
git tag -a archive/<branch>-YYYY-MM upstream/<branch> -m "Archive <context and PR reference>"
git push upstream archive/<branch>-YYYY-MM
git push upstream --delete <branch>
git fetch upstream --prune
```

This keeps the commit graph reachable and browseable on GitHub (for example,
`archive/refactor-2025-05` for PR `#512`) while keeping `upstream` branch lists clean under
[branch-hygiene-policy.md](./branch-hygiene-policy.md).
