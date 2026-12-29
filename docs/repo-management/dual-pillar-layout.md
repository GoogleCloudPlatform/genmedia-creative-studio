# Dual-Pillar Repository Layout & Path Stability

> **Purpose:** Documents the repository's dual-pillar structure — **GMCS Agent Tools** and the
> **Creative Studio Web App** — along with path-stability guarantees and contributor rules during
> our layout transition soak window.

## Current Layout (Dual-Pillar)

GenMedia Creative Studio serves two co-equal pillars from one repository:

| Path | Pillar / Role | Stability Contract |
|---|---|---|
| [`agent-tools/`](../../agent-tools/) | **GMCS Agent Tools** — installable `genmedia` Agent Plugin (v1.0.0), bundled creative skills, and consolidated generate-and-verify smoke suite | **Canonical top-level home** (promoted from `experiments/agent_tools/` in `#2332`). |
| [`.claude-plugin/marketplace.json`](../../.claude-plugin/marketplace.json) | Root Agent Plugin marketplace enabling clone-free `claude plugin marketplace add GoogleCloudPlatform/genmedia-creative-studio` and deterministic `npx skills add` discovery | **Stable root entrypoint.** Must stay in sync with `agent-tools/.claude-plugin/marketplace.json` (enforced by `agent-tools/plugins/genmedia/test-plugin.sh`). |
| [`experiments/mcp-genmedia/mcp-genmedia-go/`](../../experiments/mcp-genmedia/mcp-genmedia-go/) | Go MCP server source code (`mcp-*-go`), `install.sh`, `install-online.sh`, `configure-client.sh`, and Official MCP Registry `server.json` descriptors | **Frozen path (intentionally stays under `experiments/`).** Moving it would break Go module import paths, `go install ...@latest`, `curl \| bash` raw URLs, `.goreleaser.yaml`, `release-please-config.json`, and Official MCP Registry `repository.subfolder` metadata. |
| [`experiments/mcp-genmedia/skills/`](../../experiments/mcp-genmedia/skills/) | Full source catalog of `agentskills.io` GenMedia skills | **Stable path** for `gemini skills install --path` and `npx skills add`. |
| Root (`main.py`, `pages/`, `models/`, `deploy/`, `compliance/`, `pyproject.toml`, `Dockerfile`) | **Core Creative Studio Web App** — interactive Mesop/FastAPI studio, Terraform/IAP deployment, and OSCAL compliance artifacts | **Active root home during soak.** See [Future Direction](#future-direction) below. |
| [`experiments/agent_tools/README.md`](../../experiments/agent_tools/README.md) | Placeholder redirect stub pointing to top-level `agent-tools/` | **Retained during soak window** so existing bookmarks and external links continue resolving cleanly. |
| [`experiments/`](../../experiments/) & [`archive/`](../../archive/) | Standalone prototypes and soft-archived demos | Governed by [experiment-archive-lifecycle.md](./experiment-archive-lifecycle.md). |
| [`docs-site/`](../../docs-site/) | Starlight Documentation Hub (`GMCS Agent Tools`, `Core Web Studio`, `AI Workflows & Demos`) | Existing documentation URL slugs (`/experiments/agent-tools/`, `/experiments/mcp-genmedia/...`, `/core/...`) remain stable to prevent 404s. |

## Contributor & Agent Guardrails

1. **Where new changes belong:**
   - **Agent Plugin, bundled plugin skills, and cross-server smoke suite:** `agent-tools/` (always run `./agent-tools/plugins/genmedia/test-plugin.sh`).
   - **Go MCP servers, installers, and `configure-client.sh`:** `experiments/mcp-genmedia/mcp-genmedia-go/` (covered by `MCP GenMedia Go CI`).
   - **Core Web Studio features, Terraform, and OSCAL controls:** repository root (`pages/`, `models/`, `deploy/`, `compliance/`).
2. **Do not remove soak placeholders prematurely:** Keep `experiments/agent_tools/README.md` in place until the maintainer formally closes the soak window.
3. **Preserve Starlight slugs:** When reorganizing navigation in `docs-site/astro.config.mjs`, keep existing content paths intact (or add explicit redirects) so external links never break.
4. **Never change Go module paths casually:** Any change to `experiments/mcp-genmedia/mcp-genmedia-go/` paths requires a dedicated compatibility plan across Go modules, GitHub Releases, and the Official MCP Registry.

## Future Direction

After an observation soak period for the top-level `agent-tools/` promotion, we are evaluating
moving the standalone web studio application from the repository root into a dedicated
`./creative-studio-app/` directory so both primary Studio pillars live as sibling top-level
directories (`agent-tools/`, `creative-studio-app/`, `docs-site/`, `experiments/`, `archive/`).

No breaking root-path changes will be made without advance notice in the root `README.md`, the
Documentation Hub, and `CHANGELOG.md`.
