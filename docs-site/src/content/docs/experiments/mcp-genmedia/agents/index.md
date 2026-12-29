---
title: "Sample Agents & Harnesses for GenMedia MCP Tools"
---

Connect any MCP-compatible coding agent or harness to the Google Cloud AI GenMedia MCP servers — either via **local Go binaries** (`install-online.sh`) or **Official MCP Registry Docker OCI images** (`ghcr.io/googlecloudplatform/genmedia-*`).

## Quickstart: Generate Config for Any Harness

Use [`configure-client.sh`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh) (zero dependencies) to generate ready-to-paste JSON, TOML, YAML, or native CLI add commands for all 9 supported harnesses:

```bash
# List all supported harnesses and target config paths
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh --list-clients

# Example: Docker OCI config for Claude Code, Codex, OpenCode, Pi, or Rovo CLI
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client codex --mode docker --project "$GOOGLE_CLOUD_PROJECT"

# Example: Native CLI add commands (claude, codex, pi)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client claude --format cli --mode binary --project "$GOOGLE_CLOUD_PROJECT"
```

## Supported Agent Harnesses

**Native install (one-command plugin / extension):**

* [Claude Code](./claude-code/) — Agent Plugin (`genmedia@vaics-agent-tools`), CLI, or `.mcp.json`
* [Gemini CLI](./geminicli/) — Gemini Extension or `~/.gemini/settings.json`
* [Antigravity](./antigravity/) — `mcp_config.json` & `.agents/skills`

**Multi-harness MCP configuration (binary or Docker OCI):**

* [OpenAI Codex](./codex/) — `codex mcp add` or `~/.codex/config.toml`
* [Opencode](./opencode/) — `~/.config/opencode/opencode.json`
* [Pi Agent](./pi/) — `pi mcp add` or `~/.pi/agent/mcp.json`
* [Atlassian Rovo Dev CLI](./rovo-cli/) — `acli rovodev mcp` / `~/.rovodev/mcp.json`
* [Hermes Agent](./hermes/) — `~/.hermes/config.yaml`
* [DeepSeek Harness (dsh)](./deepseek-harness/) — `~/.dsh/cordis.patch.yml`

**Sample agent frameworks:**

* [Google ADK (Agent Development Kit)](./adk/)
* [Google Firebase Genkit](./genkit/)

**Testing / inspection:**

* [MCP Inspector](./mcp-inspector/)
