---
title: "MCP Servers for Genmedia x Atlassian Rovo Dev CLI"
---

Use the Google Cloud AI GenMedia MCP servers with **Atlassian Rovo Dev CLI** (`acli rovodev`) using either local binaries ([Installation](../index.md)) or Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`).

Config lives in `~/.rovodev/mcp.json` (which you can open and edit interactively via `acli rovodev mcp`). Each stdio entry includes `"transport": "stdio"`.

## Quickstart with `configure-client.sh`

Generate a complete 7-server Rovo Dev CLI config directly:

```bash
# Docker OCI mode (Official MCP Registry images, no Go toolchain needed)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client rovo --mode docker \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET > ~/.rovodev/mcp.json

# Or local binary mode
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client rovo --mode binary \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET > ~/.rovodev/mcp.json
```

## Docker OCI configuration (Official MCP Registry)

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
      "transport": "stdio",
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
      "transport": "stdio",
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
      "transport": "stdio",
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GOOGLE_CLOUD_PROJECT_ID",
        "GENMEDIA_BUCKET": "gs://YOUR_GENMEDIA_BUCKET"
      }
    },
    "genmedia-veo": {
      "command": "mcp-veo-go",
      "args": [],
      "transport": "stdio",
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

- **Rovo CLI (beta):** Discovers personal skills from [`~/.rovo/skills`](https://community.atlassian.com/forums/discussion/3315222/introducing-rovo-cli-beta). If `~/.rovo` exists, the interactive [source installer](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/experiments/mcp-genmedia/mcp-genmedia-go/install.sh) offers to copy all bundled GenMedia skills into `~/.rovo/skills` automatically (skipping existing entries; `--all` skips the prompt).
- **Rovo Dev CLI (`acli rovodev`):** Discovers `SKILL.md` skills from `~/.rovodev/skills` (global) and `.rovodev/skills` (workspace).

You can also install GenMedia skills via `npx skills` or copy them directly from a local clone:

```bash
# Via npx skills
npx skills add GoogleCloudPlatform/genmedia-creative-studio --list

# Or copy manually into ~/.rovo/skills (Rovo CLI) or ~/.rovodev/skills (Rovo Dev CLI)
mkdir -p ~/.rovo/skills
cp -r experiments/mcp-genmedia/skills/genmedia-* experiments/mcp-genmedia/skills/story-generator ~/.rovo/skills/
```

## Authentication

The GenMedia MCP servers call Google Cloud AI APIs from the server process, so each needs Google Cloud Application Default Credentials (ADC) and a project ID in its environment:

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project)"
```

For service accounts, set `GOOGLE_APPLICATION_CREDENTIALS` to the key file path (and pass `--adc-path` in Docker OCI mode). `GENMEDIA_BUCKET` (a `gs://` URI) is optional and sets the default GCS output destination.
