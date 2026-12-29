---
title: "MCP Servers for Genmedia x OpenAI Codex"
---

Use the Google Cloud AI GenMedia MCP servers with the OpenAI Codex CLI, which supports MCP servers as a first-class feature. The source of truth is the [Codex MCP docs](https://developers.openai.com/codex/mcp). To install local binaries, see [Installation](../index.md), or use the Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`).

Config lives in `~/.codex/config.toml`, with project overrides in `.codex/config.toml` for trusted projects.

## Quickstart with `configure-client.sh`

Generate TOML tables (including `tool_timeout_sec = 300` for Veo and Gemini Omni) or native `codex mcp add` commands:

```bash
# Generate ~/.codex/config.toml entries (Docker OCI mode)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client codex --mode docker \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET

# Or emit native `codex mcp add` commands (binary or docker mode)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client codex --format cli --mode binary \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET
```

## CLI (`codex mcp add`)

```bash
# Local binary mode
codex mcp add genmedia-veo --env GOOGLE_CLOUD_PROJECT=YOUR_GOOGLE_CLOUD_PROJECT_ID --env GENMEDIA_BUCKET=gs://YOUR_GENMEDIA_BUCKET -- mcp-veo-go
codex mcp add genmedia-nanobanana --env GOOGLE_CLOUD_PROJECT=YOUR_GOOGLE_CLOUD_PROJECT_ID --env GENMEDIA_BUCKET=gs://YOUR_GENMEDIA_BUCKET -- mcp-nanobanana-go

# Docker OCI mode (Official MCP Registry)
codex mcp add genmedia-nanobanana --env GOOGLE_CLOUD_PROJECT=YOUR_GOOGLE_CLOUD_PROJECT_ID --env GENMEDIA_BUCKET=gs://YOUR_GENMEDIA_BUCKET -- \
  docker run -i --rm -e GOOGLE_CLOUD_PROJECT -e GENMEDIA_BUCKET \
  -e GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json \
  -v "$HOME/.config/gcloud/application_default_credentials.json:/creds/adc.json:ro" \
  ghcr.io/googlecloudplatform/genmedia-nanobanana:latest
```

## TOML configuration (`~/.codex/config.toml`)

Note that environment variables live in a nested table, `[mcp_servers.<name>.env]`:

```toml
[mcp_servers.genmedia-veo]
command = "mcp-veo-go"
args = []
tool_timeout_sec = 300

[mcp_servers.genmedia-veo.env]
GOOGLE_CLOUD_PROJECT = "YOUR_GOOGLE_CLOUD_PROJECT_ID"
GENMEDIA_BUCKET = "gs://YOUR_GENMEDIA_BUCKET"

[mcp_servers.genmedia-nanobanana]
command = "docker"
args = [
  "run", "-i", "--rm",
  "-e", "GOOGLE_CLOUD_PROJECT",
  "-e", "GENMEDIA_BUCKET",
  "-e", "GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json",
  "-v", "/path/to/application_default_credentials.json:/creds/adc.json:ro",
  "ghcr.io/googlecloudplatform/genmedia-nanobanana:latest",
]

[mcp_servers.genmedia-nanobanana.env]
GOOGLE_CLOUD_PROJECT = "YOUR_GOOGLE_CLOUD_PROJECT_ID"
GENMEDIA_BUCKET = "gs://YOUR_GENMEDIA_BUCKET"
```

Run `codex mcp list` to confirm. Add the remaining servers (`gemini-omni`, `lyria`, `gemini`, `gemini-transcribe`, `chirp3`, and optional `avtool` in binary mode) the same way.

Codex's default per-tool timeout is 60s and its server startup timeout is 10s. For Veo and Gemini Omni, raise `tool_timeout_sec` on the server table.

## Agent Skills

Install GenMedia workflow skills for Codex via `npx skills`:

```bash
npx skills add GoogleCloudPlatform/genmedia-creative-studio --list
```

## Authentication

The GenMedia MCP servers call Google Cloud AI APIs from the server process, so each needs Google Cloud Application Default Credentials (ADC) and a project ID in its environment:

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project)"
```

For service accounts, set `GOOGLE_APPLICATION_CREDENTIALS` to the key file path. `GENMEDIA_BUCKET` (a `gs://` URI) is optional and sets the default GCS output destination. Long-running models like Veo and Gemini Omni need a raised per-tool timeout.
