---
title: "Agent Tools for Genmedia"
description: "Agent-facing tooling for Google Cloud AI generative media — the installable GenMedia Agent Plugin, cross-harness Agent Skills, Official MCP Registry servers, and the generate-and-verify smoke suite."
---

**Agent Tools for Genmedia** is the entry point for the agent-facing tooling that
lets AI agents and coding harnesses drive Google Cloud AI's generative media APIs
(Nano Banana, Gemini Omni, Veo, Lyria, Gemini multimodal/TTS, Gemini Transcribe,
Chirp 3 HD, and audio/video compositing with AVTool).

It corresponds to the top-level [`agent-tools/`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/tree/main/agent-tools)
directory in the repository (promoted from `experiments/agent_tools/`), which ships:

:::note[Repository layout transition]
`agent-tools/` has been promoted to a top-level repository directory alongside the web studio, with `experiments/agent_tools/` kept as a transition placeholder during our soak window. Existing docs URLs (`/experiments/agent-tools/` and `/experiments/mcp-genmedia/`) and Go MCP module paths (`experiments/mcp-genmedia/mcp-genmedia-go/`) remain stable so bookmarks, `go install`, and install scripts continue working seamlessly.
:::

1. **The `genmedia` Agent Plugin (`plugins/genmedia/`)** — an [Agent Plugins v1.0.0](https://agent-plugins.org)
   package wiring all 7 published Official MCP Registry servers and 6 creative
   workflow Agent Skills for one-command installation.
2. **Cross-harness Agent Skills (`npx skills add`)** — verified compatibility with
   the Open Agent Skills CLI across Claude Code, Codex, OpenCode, Hermes, Pi,
   Rovo CLI, Gemini CLI, Antigravity, and DeepSeek Harness.
3. **The generate-and-verify smoke suite (`smoke_generate_and_verify.sh`)** —
   end-to-end verification that each MCP server produces a real, non-empty media
   artifact.

## Installable Agent Plugin (`v3.29.0`)

The `genmedia` plugin bundles all **7 published Official MCP Registry servers**
(`nanobanana`, `gemini-omni`, `veo`, `lyria`, `gemini`, `gemini-transcribe`,
`chirp3`) via a dual SHA-256-verified download-on-launch bridge
(`bin/genmedia-launch`), alongside **6 self-contained creative workflow skills**
(`genmedia-image`, `genmedia-producer`, `genmedia-image-artist`,
`genmedia-video-editor`, `genmedia-audio-engineer`, `genmedia-voice-director`).

### Claude Code (one-command install)

```bash
# Clone-free install directly from GitHub via the root marketplace:
claude plugin marketplace add GoogleCloudPlatform/genmedia-creative-studio
claude plugin install genmedia@genmedia-creative-studio

# Or from a local checkout:
claude plugin marketplace add /path/to/genmedia-creative-studio/agent-tools
claude plugin install genmedia@vaics-agent-tools

# Confirm all 7 servers connect (first run downloads & verifies v3.29.0):
claude mcp list
```

Ensure `GOOGLE_CLOUD_PROJECT` and Google Cloud Application Default Credentials
(ADC) are configured in your environment (`gcloud auth application-default login`).
Optionally set `GENMEDIA_BUCKET=gs://your-bucket` for GCS output mode.

For full manifest, containment, and launcher details, see the
[`plugins/genmedia/README.md`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/agent-tools/plugins/genmedia/README.md).

## Cross-harness Agent Skills (`npx skills add`)

All GenMedia Agent Skills follow the [agentskills.io](https://agentskills.io)
standard and can be discovered and installed across harnesses with `npx skills`:

```bash
# List all discoverable skills directly from GitHub
npx skills add GoogleCloudPlatform/genmedia-creative-studio --list

# Install specific skills (for example, Producer and Image Artist)
npx skills add GoogleCloudPlatform/genmedia-creative-studio \
  --skill genmedia-producer \
  --skill genmedia-image-artist

# Or inspect the skills bundled in the Agent Plugin marketplace from a local clone
npx skills add ./agent-tools --list
```

See [Agent Skills](/genmedia-creative-studio/experiments/mcp-genmedia/skills/)
for the full skill catalog and harness-specific installation options.

## MCP Servers for Genmedia (Binary & Docker OCI)

The underlying Go MCP servers stay in [`experiments/mcp-genmedia/`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/tree/main/experiments/mcp-genmedia)
and are published both as GitHub Release binaries and as multi-arch Docker OCI
images on GHCR (`ghcr.io/googlecloudplatform/genmedia-*`) listed in the
[Official MCP Registry](https://registry.modelcontextprotocol.io).

For harnesses that don't yet consume Agent Plugins natively, use
`configure-client.sh` to generate ready-to-paste config or CLI commands for 9
harnesses in binary or Docker OCI mode:

```bash
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client codex --mode docker --project "$GOOGLE_CLOUD_PROJECT"
```

➡️ **See the [MCP Servers for Genmedia](/genmedia-creative-studio/experiments/mcp-genmedia/)
overview** and [Sample Agents](/genmedia-creative-studio/experiments/mcp-genmedia/agents/)
for per-harness and per-server documentation.

## The generate-and-verify smoke test

`smoke_generate_and_verify.sh` is a consolidated **generate-and-verify** smoke
test across the `mcp-genmedia-go` servers. For each server it fires one realistic
media-generation `tools/call` (via the external
[`mcptools`](https://github.com/f/mcptools) CLI) and then **verifies that a real
media artifact was produced** — a non-empty local file, or a GCS object that
`gcloud storage ls` can see.

This is intentionally stronger than each server's existing `verify.sh`, which only
does a `go build` + `tools/list` liveness check and never produces media.

### What it covers

| Server | Tool called | Notes |
|---|---|---|
| `mcp-gemini-go` | `gemini_image_generation` | |
| `mcp-nanobanana-go` | `nanobanana_image_generation` | |
| `mcp-veo-go` | `veo_t2v` | Video generation; can take minutes. Veo writes to GCS, so GCS mode is recommended for this server. |
| `mcp-lyria-go` | `lyria_generate_music` | |
| `mcp-chirp3-go` | `chirp_tts` | Supports local output and GCS upload (`gcs_bucket_uri` / `GENMEDIA_BUCKET`). |
| `mcp-omni-go` | `omni_video_generation` | Video generation; can take minutes. |
| `mcp-avtool-go` | `ffmpeg_convert_audio_wav_to_mp3` | Chained off the chirp output (converts chirp's `.wav` to `.mp3`); `SKIP`ped if `ffmpeg` is unavailable or no chirp `.wav` was produced. |

`mcp-common` is a shared library, not a server, and is skipped.
`mcp-imagen-go` is **intentionally not covered**: Imagen models were shut down
across Google (including Vertex AI) on 2026-08-17 and return HTTP 404.

### Requirements

- [`mcptools`](https://github.com/f/mcptools):
  `go install github.com/f/mcptools/cmd/mcptools@latest` (ensure
  `$(go env GOPATH)/bin` is on your `PATH`).
- A `go` toolchain (each server is built before it is called) and `jq`.
- For GCS mode: `gcloud` with application-default credentials.
- `GOOGLE_CLOUD_PROJECT` must be set (required by every server).
- `ffmpeg` — only needed by `mcp-avtool-go`; if it is absent, avtool is `SKIP`ped
  (not failed) and every other server still runs.

### Usage

```bash
# Required
export GOOGLE_CLOUD_PROJECT=your-project

# Optional: write generated media to GCS and verify with `gcloud storage ls`.
# If unset, media is written locally under ./smoke_output/ instead.
export GENMEDIA_BUCKET=gs://your-bucket/some/prefix

# Run all servers
./smoke_generate_and_verify.sh

# Run a subset
./smoke_generate_and_verify.sh veo lyria chirp

# Increase the per-call timeout (default 600s) for slow video models
SMOKE_CALL_TIMEOUT=900 ./smoke_generate_and_verify.sh
```

A per-server summary table is printed at the end, and the exit code is non-zero if
any server fails to produce verified media (a `SKIP` does not fail the run).
Verification never trusts the JSON-RPC response alone — it confirms the artifact
actually exists (listing the GCS destination prefix, or checking for a non-empty
local file), which matters because some servers, notably `mcp-veo-go`, return a
`resource_link` content type that the `mcptools` CLI cannot render even though the
media is real.

For the complete, authoritative details, see the
[`agent-tools/README.md`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/agent-tools/README.md)
in the repository.
