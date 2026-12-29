---
title: "MCP Servers for Google Cloud Genmedia APIs"
---

This repository provides Model Context Protocol (MCP) servers that enable AI agents and applications to easily integrate and leverage the full breadth and depth of Google Cloud AI's generative media APIs (Nano Banana / Gemini Image, Gemini TTS, Gemini Transcribe, Gemini Omni, Veo, Chirp 3 HD, Lyria) and advanced audio/video compositing capabilities (AVTool).

:::note[Path stability & Agent Tools elevation]
GMCS Agent Tools (`agent-tools/` and these MCP servers) are now a first-class pillar of GenMedia Creative Studio alongside the web studio. Go module source code remains at `experiments/mcp-genmedia/mcp-genmedia-go/` and these documentation URLs stay live so existing `go install` commands, `curl | bash` scripts, Official MCP Registry entries, and bookmarks never break.
:::

Each server can be enabled and run separately, allowing flexibility for environments that don't require all capabilities.

## Generative Media & Compositing Capabilities

*   **Nano Banana: Nano Banana 3 (`gemini-nano-banana-3`, default), Nano Banana 2.1 (`gemini-nano-banana-2.1`), [Gemini 3.1 Flash Image](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-1-flash-image) & [Gemini 3 Pro Image](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-pro-image)** - for image generation, editing, transparent cutouts, layered SVGs, mask edits, and 4K/8K upscaling
*   **[Veo 3 & 3.1](https://cloud.google.com/vertex-ai/generative-ai/docs/video/generate-videos)** - for video creation
*   **[Gemini TTS](https://docs.cloud.google.com/text-to-speech/docs/gemini-tts)** & **[Chirp 3 HD](https://cloud.google.com/text-to-speech/docs/chirp3-hd)** - for speech synthesis
*   **[Gemini 3.5 Transcribe](https://cloud.google.com/vertex-ai/generative-ai/docs/models/gemini/3-5-transcribe)** - for speech-to-text transcription
*   **[Lyria](https://cloud.google.com/vertex-ai/generative-ai/docs/music/generate-music)** - for music generation
*   **AVTool** - for audio/video compositing and manipulation

## 🛠️ Agent Skills

We provide a set of expert **Agent Skills** that provide AI agents (like Gemini CLI or Antigravity) with deep domain knowledge on how to use these MCP tools effectively for complex workflows.

*   `install-mcp-genmedia`: Installs the mcp-genmedia MCP servers from pre-compiled release binaries and registers them in `mcp_config.json`.
*   `build-mcp-genmedia`: Builds the mcp-genmedia Go MCP servers from source and configures them.
*   `genmedia-producer`: Orchestrates multi-step workflows like podcast creation and storyboarding.
*   `genmedia-video-editor`: Expertise in FFmpeg composition, image overlays, and GIF generation.
*   `genmedia-audio-engineer`: Specialist in high-fidelity TTS synthesis and multi-track mixing.
*   `genmedia-image-artist`: Expert in visual generation, prompt optimization, and collaborative refinement.
*   `genmedia-voice-director`: Expert in casting, directing, and generating expressive text-to-speech using Gemini TTS.
*   `story-generator`: Expert in generating full multi-scene multimedia storybooks (image, video, voice, and music) using direct, native MCP tool calls and parallel subagent orchestration, and packaging them into premium Material 3 interactive making-of reports.

See the [Agent Skills](./skills/) directory for more information on how to link or install these skills.

## Installation

**Install MCP Servers:** Choose between **Official MCP Registry / Docker (OCI)** containers (no Go toolchain required, multi-arch `linux/amd64` + `linux/arm64`) or **Pre-compiled Binaries**. For source builds and manual Go workspace setup, refer to the [Go Implementations README](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/tree/main/experiments/mcp-genmedia/mcp-genmedia-go).

### Official MCP Registry & Docker (OCI)

Seven GenMedia MCP servers are listed in the [Official MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=GoogleCloudPlatform/genmedia) and published as public multi-arch (`linux/amd64`, `linux/arm64`) STDIO container images on GitHub Container Registry (`ghcr.io`):

| Official MCP Registry Name | GHCR OCI Image | Capability |
| :--- | :--- | :--- |
| `io.github.GoogleCloudPlatform/genmedia-nanobanana` | `ghcr.io/googlecloudplatform/genmedia-nanobanana:latest` | Nano Banana (Gemini Image) generation & editing |
| `io.github.GoogleCloudPlatform/genmedia-gemini-omni` | `ghcr.io/googlecloudplatform/genmedia-gemini-omni:latest` | Gemini Omni video + audio generation |
| `io.github.GoogleCloudPlatform/genmedia-veo` | `ghcr.io/googlecloudplatform/genmedia-veo:latest` | Veo video generation |
| `io.github.GoogleCloudPlatform/genmedia-lyria` | `ghcr.io/googlecloudplatform/genmedia-lyria:latest` | Lyria music generation |
| `io.github.GoogleCloudPlatform/genmedia-gemini` | `ghcr.io/googlecloudplatform/genmedia-gemini:latest` | All-in-one Gemini (Image, TTS, Omni, Transcribe) |
| `io.github.GoogleCloudPlatform/genmedia-gemini-transcribe` | `ghcr.io/googlecloudplatform/genmedia-gemini-transcribe:latest` | Gemini 3.5 Transcribe speech-to-text |
| `io.github.GoogleCloudPlatform/genmedia-chirp3` | `ghcr.io/googlecloudplatform/genmedia-chirp3:latest` | Chirp 3 HD text-to-speech |

Example `mcp_config.json` configuration running a server over Docker STDIO with Application Default Credentials mounted read-only (setting `GENMEDIA_BUCKET` automatically uploads generated media to GCS and emits MCP `resource_link`s; pin a specific semver tag such as `:3.28.0` for reproducible deployments):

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
        "-v", "${HOME}/.config/gcloud/application_default_credentials.json:/creds/adc.json:ro",
        "ghcr.io/googlecloudplatform/genmedia-nanobanana:latest"
      ],
      "env": {
        "GOOGLE_CLOUD_PROJECT": "your-gcp-project-id",
        "GENMEDIA_BUCKET": "gs://your-genmedia-bucket"
      }
    }
  }
}
```

### Easy Installation (Pre-compiled Binaries)

For the fastest setup without needing the Go toolchain installed, you can use our online installer script. This script automatically detects your operating system and architecture, downloads the latest pre-compiled binaries from GitHub Releases, and places them in your `~/.local/bin` directory.

Run the following command in your terminal:

```bash
curl -sL https://raw.githubusercontent.com/GoogleCloudPlatform/genmedia-creative-studio/main/experiments/mcp-genmedia/mcp-genmedia-go/install-online.sh | bash
```

*Note: Ensure `~/.local/bin` is added to your system `PATH`.*


## Running the Servers

The MCP servers can be run using different transport protocols. The default is `stdio`.

To start a server in Streamable HTTP mode, use the `--transport http` flag:
```bash
mcp-nanobanana-go --transport http
```

## Configuration

The servers are configured primarily through environment variables. Key variables include:

*   `PROJECT_ID`: Your Google Cloud project ID.
*   `LOCATION`: The Google Cloud region for the APIs (e.g., `us-central1`).
*   `PORT`: The port for the HTTP server (e.g., `8080`).
*   `GENMEDIA_BUCKET`: The Google Cloud Storage bucket for media assets.

## Available MCP Servers and Capabilities

*   **Gemini Image** Generate and edit images from text prompts.
*   **Gemini TTS** Synthesize high-quality audio from text.
*   **Gemini Transcribe:** Transcribe pre-recorded audio to text (synchronous Gemini 3.5 Transcribe). Available both as the `gemini_transcribe` tool on the Gemini server and as the standalone `mcp-gemini-transcribe-go` server.
*   **Veo:** Create videos from text or images.
*   **Gemini Omni:** Generate video (with optional embedded audio) from a text prompt, optionally conditioned on input images and/or videos, via the Vertex Interactions API.
*   **Lyria:** Generate music from text prompts.
*   **Chirp 3 HD:** Synthesize high-quality audio from text.
*   **AVTool:** Perform audio/video compositing and manipulation (e.g., combining, concatenating, format conversion).

For a detailed list of tools provided by each server, refer to the [Go Implementations README](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/tree/main/experiments/mcp-genmedia/mcp-genmedia-go).

## Naming Outputs: `output_filename`

Every media-generating tool accepts a single optional `output_filename` (string)
with identical name and semantics across servers, so a client can **predict the
exact output name** from the tool and request. The same computed name is applied
consistently to the inline response, the local `output_directory`, and GCS.

*   **Precedence:** `output_filename` always wins over a server's legacy naming
    parameter; if neither is set, the server's default scheme is used. When
    `output_filename` is unset, behavior is unchanged (no regression).
*   **Extension forced to the true type:** you provide the file *stem* and the
    extension is set from the model's actual output MIME type (`hero.jpeg` on a PNG
    response → `hero.png`; a missing extension is added). **AVTool is exempt** —
    for `ffmpeg` the extension selects the output container, so AVTool keeps the
    extension you provide.
*   **Multiple outputs → `_1..n` suffix:** one output is `<stem>.<ext>`; `n > 1`
    outputs are `<stem>_1.<ext> … <stem>_n.<ext>` (1-based, no zero-padding, in
    generation order).
*   **Collisions overwrite with a warning** (re-running the same name is
    idempotent), and **path traversal is sanitized** to a single safe name.
*   **Veo** lets the Vertex API name objects (`sample_*`) and then renames
    them to `output_filename`; on success no `sample_*` originals remain.

**Deprecated legacy aliases** (still accepted; prefer `output_filename`, no
removal planned): AVTool `output_file_name`, Lyria `file_name`, and the Chirp 3 /
Gemini TTS `output_filename_prefix` (a *prefix* only — `output_filename` gives the
full name).

## Resource Links for GCS Outputs

When a tool writes an artifact to Google Cloud Storage, it additionally returns
one MCP [`resource_link`](https://modelcontextprotocol.io/specification/2025-06-18/server/tools#resource-links)
content item **per GCS artifact**, so an MCP client can address the output as a
first-class resource rather than parsing it out of the text summary.

*   **GCS sink only.** A `resource_link` is emitted **only when the artifact was
    uploaded to GCS** (`gcs_bucket_uri` or a server's bucket fallback). Inline-only
    and local-only responses are unchanged — no link is added.
*   **One link per artifact,** appended after the existing content in generation
    order (so `n` GCS artifacts produce `n` links, aligned 1..n).
*   **`uri` is the `gs://` URI** — the durable identity of the object, **not** the
    expiring V4-signed HTTPS URL. The signed URL (when generated) still appears in
    the text summary; the `resource_link` gives clients a stable handle.
*   **`name`** is the object's name, **`mimeType`** is the artifact's true output
    MIME type, and **`description`** is a 1-based human label (e.g.
    `nanobanana output 1 of 1`).
*   **Text output is unchanged (back-compat).** The `resource_link` items are
    *appended*; the existing text content is byte-for-byte identical to before this
    feature.

**In scope:** Gemini Image, Gemini TTS, Chirp 3 HD, Veo, Lyria, Nanobanana, and Gemini Omni. **Out of scope:** AVTool does not emit
`resource_link` items.

## Authentication

The servers use Google's Application Default Credentials (ADC). Ensure you have authenticated by one of the following methods:

1.  Set up ADC: `gcloud auth application-default login`
2.  Set the `GOOGLE_APPLICATION_CREDENTIALS` environment variable to the path of your service account key file.

You may also need to grant your user or service account access to the Google Cloud Storage bucket:
```bash
gcloud storage buckets add-iam-policy-binding gs://BUCKET_NAME \
  --member=user:user@email.com \
  --role=roles/storage.objectUser
```

## Client Configurations

The MCP servers can be used with various clients and hosts. A sample MCP configuration JSON can be found at [genmedia-config.json](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/experiments/mcp-genmedia/sample-agents/mcp-inspector/genmedia-config.json).

This repository provides AI application samples for:

* [Claude Code](./agents/claude-code/)
* [Gemini CLI](./agents/geminicli/)
* [Antigravity](./agents/antigravity/)
* [OpenAI Codex](./agents/codex/)
* [Opencode](./agents/opencode/)
* [DeepSeek Harness](./agents/deepseek-harness/)
* [Hermes](./agents/hermes/)
* [Google ADK (Agent Development Kit)](./agents/adk/)
* [Google Firebase Genkit](./agents/genkit/)
* [MCP Inspector](./agents/mcp-inspector/)

## Development and Contribution

For those interested in extending the existing servers or creating new ones, the `mcp-genmedia-go` directory contains a more detailed `README.md` with information on the architecture and development process. Please refer to the [mcp-genmedia-go/README.md](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/tree/main/experiments/mcp-genmedia/mcp-genmedia-go) for more information.

## License

Apache 2.0

## Disclaimer

This is not an officially supported Google product.
