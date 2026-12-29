# Moved to [`agent-tools/`](../../agent-tools/)

> **Transition Notice:** `experiments/agent_tools/` has been promoted to a top-level
> directory at **[`agent-tools/`](../../agent-tools/)** as part of elevating GMCS Agent
> Tools alongside the Core Creative Studio application. This placeholder stub is
> retained during the transition soak period so existing bookmarks and links continue
> to resolve.

## Updated Entrypoints

- **Agent Tools overview & smoke suite:** [`agent-tools/README.md`](../../agent-tools/README.md)
- **`genmedia` Agent Plugin (all 7 Official MCP Registry servers + 6 skills):** [`agent-tools/plugins/genmedia/README.md`](../../agent-tools/plugins/genmedia/README.md)
- **Clone-free Claude Code plugin install (via root marketplace):**
  ```bash
  claude plugin marketplace add GoogleCloudPlatform/genmedia-creative-studio
  claude plugin install genmedia@genmedia-creative-studio
  ```
- **Cross-harness Agent Skills (`npx skills add`):**
  ```bash
  npx skills add GoogleCloudPlatform/genmedia-creative-studio --list
  ```
- **Go MCP server source code:** Remains at [`experiments/mcp-genmedia/mcp-genmedia-go/`](../mcp-genmedia/mcp-genmedia-go/) to preserve Go module import paths and release/install URLs.
