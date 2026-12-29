---
title: "MCP Servers for Genmedia x Hermes"
---

Use the Google Cloud AI GenMedia MCP servers with Nous Research's [Hermes Agent](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp) via local binaries ([Installation](../index.md)) or Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`).

Config lives in `~/.hermes/config.yaml` under the top-level `mcp_servers:` key (secrets can also go in `~/.hermes/.env`).

## Quickstart with `configure-client.sh`

```bash
# Docker OCI mode (Official MCP Registry)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client hermes --mode docker \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET

# Local binary mode
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client hermes --mode binary \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET
```

## YAML configuration (`~/.hermes/config.yaml`)

```yaml
mcp_servers:
  genmedia-veo:
    command: "mcp-veo-go"
    args: []
    env:
      GOOGLE_CLOUD_PROJECT: "YOUR_GOOGLE_CLOUD_PROJECT_ID"
      GENMEDIA_BUCKET: "gs://YOUR_GENMEDIA_BUCKET"
      MCP_SERVER_REQUEST_TIMEOUT: "60000"
  genmedia-nanobanana:
    command: "docker"
    args:
      - "run"
      - "-i"
      - "--rm"
      - "-e"
      - "GOOGLE_CLOUD_PROJECT"
      - "-e"
      - "GENMEDIA_BUCKET"
      - "-e"
      - "GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json"
      - "-v"
      - "/path/to/application_default_credentials.json:/creds/adc.json:ro"
      - "ghcr.io/googlecloudplatform/genmedia-nanobanana:latest"
    env:
      GOOGLE_CLOUD_PROJECT: "YOUR_GOOGLE_CLOUD_PROJECT_ID"
      GENMEDIA_BUCKET: "gs://YOUR_GENMEDIA_BUCKET"
```

Add the remaining servers (`gemini-omni`, `lyria`, `gemini`, `gemini-transcribe`, `chirp3`, and optional `avtool` in binary mode) the same way.

Hermes also provides CLI helpers: `hermes mcp` (interactive), `hermes mcp add <name>`, `hermes mcp install <name>`, and a runtime `/reload-mcp` command.

Migration note (from the Hermes docs): an `mcpServers` block in `~/.claude.json` maps to `mcp_servers` in Hermes' `config.yaml`.

## Agent Skills

Hermes is [agentskills.io](https://agentskills.io)-compatible and stores user skills in `~/.hermes/skills/`, so the GenMedia skills install cleanly via `npx skills add GoogleCloudPlatform/genmedia-creative-studio`.

## Authentication

The GenMedia MCP servers call Google Cloud AI APIs from the server process, so each needs Google Cloud Application Default Credentials (ADC) and a project ID in its environment:

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project)"
```

For service accounts, set `GOOGLE_APPLICATION_CREDENTIALS` to the key file path. `GENMEDIA_BUCKET` (a `gs://` URI) is optional and sets the default GCS output destination. Long-running models like Veo and Gemini Omni need a raised per-tool timeout.
