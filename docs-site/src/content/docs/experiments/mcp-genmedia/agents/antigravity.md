---
title: "GenMedia MCP Servers for Antigravity"
---

Use the Google Cloud AI GenMedia MCP servers and Agent Skills directly within [Antigravity](https://antigravity.google/docs/) (`agy`) via either local binaries ([Installation](../index.md)) or Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`).

## 1. Configure MCP Servers

Antigravity manages custom MCP servers via `~/.gemini/antigravity-cli/mcp_config.json` (or via **MCP Store → Manage MCP Servers → View raw config** in the editor).

### Quickstart with `configure-client.sh`

Generate a ready-to-paste `mcp_config.json` covering all 7 published Official MCP Registry servers (`nanobanana`, `gemini-omni`, `veo`, `lyria`, `gemini`, `gemini-transcribe`, `chirp3`) in either Docker OCI or local binary mode:

```bash
# Official MCP Registry Docker OCI mode (no Go toolchain needed)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client antigravity --mode docker \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET

# Or local binary mode (add --servers all-with-avtool to include mcp-avtool-go)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client antigravity --mode binary \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET
```

### Manual Docker OCI snippet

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
    }
  }
}
```

Ensure Google Cloud Application Default Credentials (ADC) are active (`gcloud auth application-default login`) and `GOOGLE_CLOUD_PROJECT` is set.

## 2. Install expert Agent Skills

Antigravity discovers Agent Skills from `.agents/skills/` (workspace) or `~/.gemini/antigravity/skills/` (global).

### Cross-harness install (`npx skills add`)

```bash
npx skills add GoogleCloudPlatform/genmedia-creative-studio --list
npx skills add GoogleCloudPlatform/genmedia-creative-studio --skill genmedia-producer --skill genmedia-image-artist
```

### Workspace Installation (local clone)

```bash
mkdir -p .agents/skills
cp -r experiments/mcp-genmedia/skills/genmedia-* experiments/mcp-genmedia/skills/story-generator .agents/skills/
```

### Global Installation (local clone)

```bash
mkdir -p ~/.gemini/antigravity/skills
cp -r experiments/mcp-genmedia/skills/genmedia-* experiments/mcp-genmedia/skills/story-generator ~/.gemini/antigravity/skills/
```

### Available Skills

- `genmedia-producer`: Orchestrator for multi-step media workflows (podcasts, storyboards, cross-server pipelines).
- `genmedia-image-artist`: Expert in Nano Banana 3 image generation, mask editing, transparent cutouts, SVGs, and 4K/8K upscaling.
- `genmedia-video-editor`: Expert in Gemini Omni & Veo video generation plus FFmpeg composition, overlays, and GIFs.
- `genmedia-audio-engineer`: Specialist in Chirp 3 HD / Gemini TTS speech synthesis, Lyria music generation, and multi-track mixing.
- `genmedia-voice-director`: Expert in expressive Gemini TTS casting, personas, two-speaker dialogue, and multi-take direction.
- `story-generator`: End-to-end multi-scene multimedia storybook producer with interactive HTML making-of reports.
