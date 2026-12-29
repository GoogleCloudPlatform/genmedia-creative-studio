---
title: "MCP Servers for Genmedia x Pi Agent"
---

Use the Google Cloud AI GenMedia MCP servers with **Pi** (`pi-agent`) using either local binaries ([Installation](../index.md)) or Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`).

Config lives in `~/.pi/agent/mcp.json` (global) or `.pi/mcp.json` (project).

## Quickstart with `configure-client.sh`

Generate a complete 7-server Pi config or `pi mcp add` commands directly:

```bash
# Write JSON config using Official MCP Registry Docker OCI images
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client pi --mode docker \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET > ~/.pi/agent/mcp.json

# Or emit native `pi mcp add` CLI commands (local binary mode)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client pi --format cli --mode binary --servers nanobanana,veo,lyria
```

> **Note:** `pi mcp add` does not accept `--env` flags directly. When using `--format cli`, export `GOOGLE_CLOUD_PROJECT` (and optional `GENMEDIA_BUCKET`) in your shell environment, or use `--format config` to write explicit per-server `env` blocks into `~/.pi/agent/mcp.json`.

## Docker OCI configuration (Official MCP Registry)

No Go toolchain or local binary install is required when launching the published multi-arch images from GHCR (`ghcr.io/googlecloudplatform/genmedia-*`):

```json
{
  "mcpServers": {
    "genmedia-nanobanana": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "-e", "GOOGLE_CLOUD_PROJECT",
        "-e", "GENMEDIA_BUCKET",
        "-e", "GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json",
        "-v", "/path/to/application_default_credentials.json:/creds/adc.json:ro",
        "ghcr.io/googlecloudplatform/genmedia-nanobanana:latest"
      ],
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET"
      }
    },
    "genmedia-veo": {
      "command": "docker",
      "args": [
        "run", "-i", "--rm",
        "-e", "GOOGLE_CLOUD_PROJECT",
        "-e", "GENMEDIA_BUCKET",
        "-e", "GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json",
        "-v", "/path/to/application_default_credentials.json:/creds/adc.json:ro",
        "ghcr.io/googlecloudplatform/genmedia-veo:latest"
      ],
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET"
      }
    }
  }
}
```

## Local binary configuration

```json
{
  "mcpServers": {
    "genmedia-nanobanana": {
      "command": "mcp-nanobanana-go",
      "args": [],
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET"
      }
    },
    "genmedia-veo": {
      "command": "mcp-veo-go",
      "args": [],
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET"
      }
    }
  }
}
```

Add the remaining servers (`gemini-omni`, `lyria`, `gemini`, `gemini-transcribe`, `chirp3`, and optional `avtool` in binary mode) the same way or via `--servers all`.

## Agent Skills

Install the GenMedia creative workflow skills for Pi via the Open Agent Skills CLI:

```bash
npx skills add GoogleCloudPlatform/genmedia-creative-studio --list
npx skills add GoogleCloudPlatform/genmedia-creative-studio --skill genmedia-producer --skill genmedia-image-artist
```

## Authentication

The GenMedia MCP servers call Google Cloud AI APIs from the server process, so each needs Google Cloud Application Default Credentials (ADC) and a project ID in its environment:

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project)"
```

For service accounts, set `GOOGLE_APPLICATION_CREDENTIALS` to the key file path (and pass `--adc-path` in Docker OCI mode). `GENMEDIA_BUCKET` (a `gs://` URI) is optional and sets the default GCS output destination.
