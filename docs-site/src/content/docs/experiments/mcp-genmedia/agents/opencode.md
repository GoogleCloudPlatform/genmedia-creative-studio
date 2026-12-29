---
title: "MCP Servers for Genmedia x Opencode"
---

Use the Google Cloud AI GenMedia MCP servers with [Opencode](https://opencode.ai/docs/mcp-servers/) (`sst/opencode`), which supports local (stdio) and remote MCP servers. Launch them via local binaries ([Installation](../index.md)) or Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`).

Add servers under the top-level `mcp` key of `opencode.json` (project) or `~/.config/opencode/opencode.json` (global). Note that `command` is a JSON array (`argv`), the env key is `environment`, and each server needs `"type": "local"` and `"enabled": true`.

## Quickstart with `configure-client.sh`

```bash
# Docker OCI mode (Official MCP Registry)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client opencode --mode docker \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET > ~/.config/opencode/opencode.json

# Or local binary mode
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client opencode --mode binary \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET > opencode.json
```

## Manual JSON configuration

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "genmedia-veo": {
      "type": "local",
      "command": ["mcp-veo-go"],
      "enabled": true,
      "environment": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET",
        "MCP_SERVER_REQUEST_TIMEOUT": "60000"
      }
    },
    "genmedia-nanobanana": {
      "type": "local",
      "command": [
        "docker", "run", "-i", "--rm",
        "-e", "GOOGLE_CLOUD_PROJECT",
        "-e", "GENMEDIA_BUCKET",
        "-e", "GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json",
        "-v", "/path/to/application_default_credentials.json:/creds/adc.json:ro",
        "ghcr.io/googlecloudplatform/genmedia-nanobanana:latest"
      ],
      "enabled": true,
      "environment": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET"
      }
    }
  }
}
```

There is no CLI to add a stdio server, so edit the JSON (or generate it with `configure-client.sh`). Add the remaining servers (`gemini-omni`, `lyria`, `gemini`, `gemini-transcribe`, `chirp3`, and optional `avtool` in binary mode) the same way.

## Agent Skills

Opencode reads Agent Skills from `.opencode/skills`, `.claude/skills`, and `.agents/skills` (see the [Skills docs](https://opencode.ai/docs/skills/)), so the GenMedia skills install cleanly with `npx skills`:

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
