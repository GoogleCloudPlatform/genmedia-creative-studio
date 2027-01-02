---
title: "MCP Servers for Genmedia x Claude Code"
---

Use the Google Cloud AI GenMedia MCP servers with [Claude Code](https://docs.claude.com/en/docs/claude-code/overview) via the one-command Agent Plugin, Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`), or local Go binaries ([Installation](../index.md)).

## Agent Plugin (recommended)

Claude Code can install all **7 published GenMedia MCP servers** (`nanobanana`, `gemini-omni`, `veo`, `lyria`, `gemini`, `gemini-transcribe`, `chirp3`) and **6 bundled workflow Agent Skills** in one command, with no manual config:

```bash
# Clone-free install directly from GitHub via the root marketplace:
claude plugin marketplace add GoogleCloudPlatform/genmedia-creative-studio
claude plugin install genmedia@genmedia-creative-studio

# Or from a local checkout:
claude plugin marketplace add /path/to/genmedia-creative-studio/agent-tools
claude plugin install genmedia@vaics-agent-tools

# Confirm all 7 servers connect (first run downloads & SHA-256 verifies the pinned release):
claude mcp list        # -> plugin:genmedia:nanobanana, plugin:genmedia:veo, ...
```

For the download-on-launch launcher, credentials, and bundled skills, see the [plugin README](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/agent-tools/plugins/genmedia/README.md).

## Quickstart with `configure-client.sh` (Binary or Docker OCI)

Generate a project `.mcp.json` or native `claude mcp add` commands for any subset of servers:

```bash
# Generate .mcp.json using Official MCP Registry Docker OCI images
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client claude --mode docker \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET > .mcp.json

# Or emit native `claude mcp add` CLI commands (binary or docker mode)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client claude --format cli --mode binary \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET
```

## Manual MCP configuration

Both methods below follow the [Claude Code MCP docs](https://docs.claude.com/en/docs/claude-code/mcp).

### CLI (`claude mcp add`)

```bash
# Local binary mode
claude mcp add genmedia-veo --env GOOGLE_CLOUD_PROJECT=YOUR_GOOGLE_CLOUD_PROJECT_ID --env GENMEDIA_BUCKET=gs://YOUR_GENMEDIA_BUCKET -- mcp-veo-go
claude mcp add genmedia-nanobanana --env GOOGLE_CLOUD_PROJECT=YOUR_GOOGLE_CLOUD_PROJECT_ID --env GENMEDIA_BUCKET=gs://YOUR_GENMEDIA_BUCKET -- mcp-nanobanana-go

# Docker OCI mode (Official MCP Registry)
claude mcp add genmedia-nanobanana --env GOOGLE_CLOUD_PROJECT=YOUR_GOOGLE_CLOUD_PROJECT_ID --env GENMEDIA_BUCKET=gs://YOUR_GENMEDIA_BUCKET -- \
  docker run -i --rm -e GOOGLE_CLOUD_PROJECT -e GENMEDIA_BUCKET \
  -e GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json \
  -v "$HOME/.config/gcloud/application_default_credentials.json:/creds/adc.json:ro" \
  ghcr.io/googlecloudplatform/genmedia-nanobanana:latest
```

### Project `.mcp.json`

```json
{
  "mcpServers": {
    "genmedia-veo": {
      "command": "mcp-veo-go",
      "args": [],
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET",
        "MCP_SERVER_REQUEST_TIMEOUT": "60000"
      }
    },
    "genmedia-nanobanana": {
      "command": "mcp-nanobanana-go",
      "args": [],
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET"
      }
    }
  }
}
```

Run `claude mcp list` to verify connection status. Add the remaining servers (`gemini-omni`, `lyria`, `gemini`, `gemini-transcribe`, `chirp3`, and optional `avtool` in binary mode) the same way.

## Authentication

The GenMedia MCP servers call Google Cloud AI APIs from the server process, so each needs Google Cloud Application Default Credentials (ADC) and a project ID in its environment:

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project)"
```

For service accounts, set `GOOGLE_APPLICATION_CREDENTIALS` to the key file path. `GENMEDIA_BUCKET` (a `gs://` URI) is optional and sets the default GCS output destination. Long-running models like Veo and Gemini Omni need a raised per-tool timeout.
