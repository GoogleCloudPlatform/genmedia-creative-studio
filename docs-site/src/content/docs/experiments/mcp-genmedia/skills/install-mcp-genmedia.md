---
title: "Install MCP GenMedia"
name: install-mcp-genmedia
description: Installs Google Cloud AI GenMedia MCP servers (Nano Banana, Gemini Omni, Veo, Lyria, Gemini, Gemini Transcribe, Chirp 3 HD, AVTool) via pre-compiled release binaries or Official MCP Registry Docker OCI images, and generates client config for 9 agent harnesses. Use when required media synthesis tools are missing or inactive.
license: Apache-2.0
---

# Install GenMedia MCP Servers (Binaries or Official MCP Registry OCI)

This skill provides clone-free instructions to install and configure the Google Cloud AI GenMedia Model Context Protocol (MCP) servers using either **pre-compiled Go release binaries** or **Official MCP Registry Docker OCI images** (`ghcr.io/googlecloudplatform/genmedia-*`).

## When to Invoke this Skill

* Required media synthesis tools (`nanobanana_image_generation`, `omni_video_generation`, `veo_t2v`, `lyria_generate_music`, `gemini_audio_tts`, `chirp_tts`, `transcribe_audio`, or `ffmpeg_*`) are not present in your active tool list.
* You want a fast, clone-free setup without installing the Go toolchain.

---

## Option A: Pre-compiled Release Binaries (Recommended for Local + AVTool)

Fetch and run the official installer, which detects your OS/architecture, downloads the latest release binaries from GitHub Releases, and extracts them into `~/.local/bin/`:

```bash
curl -sL https://raw.githubusercontent.com/GoogleCloudPlatform/genmedia-creative-studio/main/experiments/mcp-genmedia/mcp-genmedia-go/install-online.sh | bash
```

*Note: Ensure `~/.local/bin` is on your `PATH`.*

## Option B: Official MCP Registry Docker OCI Images (No Binary Install)

All 7 core Google Cloud AI GenMedia MCP servers are published as multi-arch (`linux/amd64`, `linux/arm64`) OCI containers on GHCR and listed in the [Official MCP Registry](https://registry.modelcontextprotocol.io):

* `ghcr.io/googlecloudplatform/genmedia-nanobanana:latest`
* `ghcr.io/googlecloudplatform/genmedia-gemini-omni:latest`
* `ghcr.io/googlecloudplatform/genmedia-veo:latest`
* `ghcr.io/googlecloudplatform/genmedia-lyria:latest`
* `ghcr.io/googlecloudplatform/genmedia-gemini:latest`
* `ghcr.io/googlecloudplatform/genmedia-gemini-transcribe:latest`
* `ghcr.io/googlecloudplatform/genmedia-chirp3:latest`

*(For `mcp-avtool-go`, use Option A with a local `ffmpeg` installation.)*

---

## Configuration & Registration

### 1. Generate Config or CLI Commands with `configure-client.sh`

Use the zero-dependency `configure-client.sh` generator to emit ready-to-paste JSON, TOML, YAML, or native CLI add commands for any of the 9 supported harnesses (`claude`, `codex`, `opencode`, `hermes`, `dsh`, `pi`, `rovo`, `gemini`, `antigravity`):

```bash
# Run directly from a checkout or fetch on the fly:
curl -fsSL https://raw.githubusercontent.com/GoogleCloudPlatform/genmedia-creative-studio/main/experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  | bash -s -- --client antigravity --mode binary --bin-dir "$HOME/.local/bin" --project YOUR_GCP_PROJECT

# Or generate Official MCP Registry Docker OCI config for any harness:
curl -fsSL https://raw.githubusercontent.com/GoogleCloudPlatform/genmedia-creative-studio/main/experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  | bash -s -- --client claude --mode docker --project YOUR_GCP_PROJECT
```

Or add the binaries manually to your client's MCP config (for example `~/.gemini/antigravity-cli/mcp_config.json` or `.mcp.json`). Use `GOOGLE_CLOUD_PROJECT` (and omit `LOCATION` unless overriding each server's recommended default region/global endpoint):

```json
{
  "mcpServers": {
    "genmedia-nanobanana": {
      "command": "/Users/YOUR_USER/.local/bin/mcp-nanobanana-go",
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GCP_PROJECT"
      }
    },
    "genmedia-lyria": {
      "command": "/Users/YOUR_USER/.local/bin/mcp-lyria-go",
      "env": {
        "GOOGLE_CLOUD_PROJECT": "YOUR_GCP_PROJECT"
      }
    },
    "genmedia-avtool": {
      "command": "/Users/YOUR_USER/.local/bin/mcp-avtool-go"
    }
  }
}
```

Ensure Google Cloud Application Default Credentials (ADC) are active (`gcloud auth application-default login`), or set `GOOGLE_APPLICATION_CREDENTIALS` for a service account. Optionally set `GENMEDIA_BUCKET=gs://your-bucket` for GCS output mode.

### 2. Antigravity CLI (`agy`) Plugin Sync

If you are running the **Antigravity CLI (`agy`)** and want to sync expert skills and MCP servers configured under your Gemini config:

```bash
antigravity plugin import gemini
```

### 3. Reload and Verify the Session

Reload your client so the newly registered tool definitions activate:

* **Gemini CLI:** run `/skills reload` or restart the session.
* **Claude Code:** run `claude mcp list` to verify connection status.
* **OpenAI Codex:** run `codex mcp list`.
* **Antigravity (`agy`):** exit and restart the session (`antigravity --continue` or a new session).
