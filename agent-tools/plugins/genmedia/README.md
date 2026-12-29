# genmedia — Agent Plugin

Packages all **7 published Google Cloud AI GenMedia MCP servers** and **6 creative
workflow Agent Skills** as an installable [Agent Plugin](https://agent-plugins.org)
so an Agent-Plugins-aware client can install one plugin and get the servers
**launchable** — no manual binary build and no hand-edited MCP client config.

## Wired MCP servers (`v3.29.0`)

Every server published to the Official MCP Registry (`ghcr.io/googlecloudplatform/genmedia-*`)
is wired in both `mcp.json` and `.mcp.json`:

| Plugin server key | Binary | Capabilities |
|---|---|---|
| `nanobanana` | `mcp-nanobanana-go` | Image generation & editing (Nano Banana / Gemini image models) |
| `gemini-omni` | `mcp-omni-go` | Unified multimodal generation (Gemini Omni video & image) |
| `veo` | `mcp-veo-go` | Text-to-video, image-to-video, extend, and interpolation (Veo) |
| `lyria` | `mcp-lyria-go` | Music & audio clip generation (Lyria) |
| `gemini` | `mcp-gemini-go` | Multimodal Gemini image generation & expressive Gemini TTS |
| `gemini-transcribe` | `mcp-gemini-transcribe-go` | Audio transcription & speaker diarization via Gemini |
| `chirp3` | `mcp-chirp3-go` | High-definition speech synthesis (Chirp 3 HD) |

> **Note on `mcp-avtool-go`:** `avtool` is intentionally not wired by default in
> this plugin because it requires a local `ffmpeg` installation at runtime. If you
> have `ffmpeg` installed, you can add it manually via
> [`configure-client.sh`](../../../experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh)
> (`--mode binary --servers all-with-avtool`).

## What's here

| File | Purpose |
|---|---|
| `plugin.json` | Agent Plugins v1.0.0 manifest (closed schema, pinned to `3.29.0`). |
| `mcp.json` | Agent Plugins v1.0.0 MCP launch descriptor (all 7 servers, stdio). Spec-canonical form. |
| `.mcp.json` | **Claude Code**-native MCP descriptor (all 7 servers; see [Client compatibility](#client-compatibility)). |
| `bin/genmedia-launch` | POSIX download-on-launch launcher (linux/darwin) with dual SHA-256 verification. |
| `skills/*/SKILL.md` | 6 bundled Agent Skills (strictly contained inside the plugin root). |
| `test-plugin.sh` | Hermetic validator checking manifests, server parity, pins, containment, and skill frontmatter. |
| `.gitignore` | Keeps the runtime download cache out of git. |

## Bundled Skills

Alongside the launchable servers, this plugin ships **6 Agent Skills** — workflow
expertise that *calls* the GenMedia MCP tools. Every skill is self-contained inside
`plugins/genmedia/skills/` (no symlinks or `../` escapes, per Agent Plugins §4.1).

| Skill | Focus |
|---|---|
| `genmedia-image` | Single-purpose Nanobanana still image generation with existence verification (local & GCS). |
| `genmedia-image-artist` | Nano Banana 3 visuals, transparent cutouts, layered SVGs, mask edits, upscaling, and refinement. |
| `genmedia-producer` | High-level multi-step production orchestrator (storyboards, podcasts, cross-server pipelines). |
| `genmedia-video-editor` | Video generation & composition workflows across Gemini Omni, Veo, and optional AVTool. |
| `genmedia-audio-engineer` | Speech synthesis, Lyria music scoring, and multi-track audio layering. |
| `genmedia-voice-director` | Expressive Gemini TTS casting, personas, two-speaker dialogue, and "take 3 on the bounce" direction. |

## How it works — download on launch

Agent Plugins have **no install/fetch phase**: `mcp.json` describes *how to
launch* a server, not *how to obtain* it, and its `command` is a fixed string
that cannot select a per-OS/arch binary at runtime. The GenMedia servers are
distributed as a **single GoReleaser release** containing all binaries per
platform. `bin/genmedia-launch` bridges that gap. On first launch of any server it:

1. **Detects** OS/arch (`uname`) → maps to the release asset
   `genmedia-mcp-servers_<os>_<arch>.tar.gz`.
2. **Downloads** that tarball + the release `checksums.txt` from the pinned
   GitHub Release (default tag **`v3.29.0`**).
3. **Verifies** the tarball's SHA-256 against **both** a value pinned inside the
   launcher **and** the downloaded `checksums.txt`. A mismatch on either aborts
   before anything runs — this rejects a corrupted download *and* a
   moved/re-tagged release.
4. **Extracts** all server binaries into a persistent writable cache.
5. **Execs** the requested server, which speaks MCP over stdio.

First launch downloads one tarball once; every server then runs from that single
extraction, and subsequent launches are **exec-only** (no re-download). The binary
embeds its version (`-X main.version`), so provenance is checkable — the pinned
`v3.29.0` binaries report `Version: 3.29.0`.

### Pinning / updating the server version

The release is pinned in three coordinated places — the launcher's `PINNED_TAG`
(+ its `PINNED_SHA256_*` values), `plugin.json` (`version`), and the
`GENMEDIA_RELEASE_TAG` env value in `mcp.json` and `.mcp.json`. Run
`./test-plugin.sh` after bumping to confirm everything stays in lockstep. Setting
`GENMEDIA_RELEASE_TAG` to a *different* tag at runtime downloads that release and
verifies it against its own `checksums.txt` only (with a warning).

## Credentials & configuration

Secrets and project config are **never** baked into the distributable manifest.
The manifests set only non-secret operational values (the pinned release tag).
Supply runtime configuration through **your own environment**:

| Variable | Required | Purpose |
|---|---|---|
| `GOOGLE_CLOUD_PROJECT` | **Yes** | Google Cloud project for Google Cloud AI calls. |
| Application Default Credentials (ADC) | **Yes** | `gcloud auth application-default login`, or a service-account identity (`GOOGLE_APPLICATION_CREDENTIALS`). |
| `GENMEDIA_BUCKET` | Optional | Default GCS destination (`gs://bucket/prefix`). Enables "GCS mode". |
| `LOCATION` | Optional | Google Cloud region override; defaults per server (e.g. `global` / `us-central1`). |

### Output modes

- **Local mode (default):** pass `output_directory` to a tool; the artifact is
  written to that local path.
- **GCS mode:** pass `gcs_bucket_uri` (or set `GENMEDIA_BUCKET`); the artifact is
  written to GCS. In GCS mode servers return an MCP `resource_link` content type
  that some clients cannot render inline even though the file was written — always
  **verify by destination listing** (`gcloud storage ls <prefix>`).

## Install

### Claude Code (1-command plugin install)

```bash
# Clone-free install directly from GitHub via the root marketplace:
claude plugin marketplace add GoogleCloudPlatform/genmedia-creative-studio
claude plugin install genmedia@genmedia-creative-studio

# Or from a local checkout of this repo:
claude plugin marketplace add /path/to/genmedia-creative-studio/agent-tools
claude plugin install genmedia@vaics-agent-tools

# Confirm all 7 servers connect (first run downloads and verifies v3.29.0):
claude mcp list        # -> plugin:genmedia:nanobanana, plugin:genmedia:veo, ...
```

### Cross-harness skills (`npx skills add`)

For any [agentskills.io](https://agentskills.io)-compatible harness (Claude Code,
OpenAI Codex, OpenCode, Hermes, Pi, Rovo CLI, Gemini CLI, Antigravity, DeepSeek
Harness), you can install skills directly with the Open Agent Skills CLI:

```bash
# List all discoverable skills in the repository
npx skills add GoogleCloudPlatform/genmedia-creative-studio --list

# Install specific GenMedia skills interactively or non-interactively
npx skills add GoogleCloudPlatform/genmedia-creative-studio --skill genmedia-producer --skill genmedia-image-artist

# Or target this plugin's marketplace manifest directly from a local checkout
npx skills add ./agent-tools --list
```

### Other MCP harnesses (binary or Docker OCI)

For harnesses that don't yet consume Agent Plugins natively — or if you prefer
running the Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`) —
use [`configure-client.sh`](../../../experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh)
to generate ready-to-paste config or CLI commands for 9 harnesses:

```bash
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client codex --mode docker --project "$GOOGLE_CLOUD_PROJECT"
```

## Client compatibility

Two MCP descriptors ship here because the ecosystem hasn't fully converged:

- **`mcp.json`** — the Agent Plugins v1.0.0 canonical form: relative
  `command: ./bin/genmedia-launch`, `cwd: ${PLUGIN_ROOT}`, cache under
  `${PLUGIN_DATA}`.
- **`.mcp.json`** — what **Claude Code** reads. Claude Code resolves `command`
  against the process working directory (not `${PLUGIN_ROOT}`) and provides its
  own `${CLAUDE_PLUGIN_ROOT}` placeholder, so it uses
  `command: ${CLAUDE_PLUGIN_ROOT}/bin/genmedia-launch`. Claude Code's plugin
  marketplace manifest also requires an `owner` object (see
  `../../.claude-plugin/marketplace.json`).

Both wire the **exact same 7 servers**, launcher, and pinned `v3.29.0` release.

## Containment

Per Agent Plugins §4.1, every path a client resolves stays inside the plugin
root. The `command` is inside the plugin (`./bin/genmedia-launch`); downloaded
binaries are written only to the client-designated writable cache
(`${PLUGIN_DATA}` for spec clients, or `~/.cache/genmedia/bin` as a standalone
fallback) — never via a `../` escape, and the plugin contains no symlinks.
