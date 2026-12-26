# `mcp-gemini-go` MCP Server

This server provides an MCP interface to Google's Gemini models, allowing for multimodal content generation.

## Tools

### `gemini_image_generation`

Generates content (text and/or images) based on a multimodal prompt.

**Parameters:**

- `prompt` (string, required unless `task="upscale"` with an input image): The text prompt for content generation or editing.
- `model` (string, optional): The specific Gemini (image) model to use. Defaults to `gemini-nano-banana-3` (aliases: `Nano Banana 3`, `nano-banana-3`; `global` endpoint only). Other supported models include `gemini-nano-banana-2.1` (Nano Banana 2.1), `gemini-3.1-flash-image` (Nano Banana 2), `gemini-3.1-flash-lite-image` (Nano Banana 2 Lite), and `gemini-3-pro-image` (Nano Banana Pro). See `../mcp-common/models.go` for the full registry and constraints.
- `aspect_ratio` (string, optional): Aspect ratio of the generated image(s). Defaults to `1:1` unless omitted with custom `WIDTHxHEIGHT`. `gemini-nano-banana-3` supports 14 presets: `1:1`, `3:2`, `2:3`, `3:4`, `1:4`, `4:1`, `4:3`, `4:5`, `5:4`, `1:8`, `8:1`, `9:16`, `16:9`, `21:9` (note: `9:21` is not supported on Nano Banana 3). Supported ratios are model-dependent.
- `image_size` (string, optional): Size of the generated image(s): `1K` (default), `2K`, `4K`, `8K` (~67 MP, Nano Banana 3), or custom `WIDTHxHEIGHT` (~512x512 to ~2048x2048 on Nano Banana 3 when `aspect_ratio` is omitted). Supported sizes are model-dependent.
- `images` (string array, optional): A list of local file paths or `gs://` URIs for input images (up to 14 recommended on Nano Banana 3), plus videos and PDFs.
- `output_mime_type` (string, optional): Output MIME type: `image/png` or `image/jpeg`. Forced to `image/png` when `background="transparent"`.
- `thinking_level` (string, optional): Reasoning effort: `minimal`, `medium` (default), or `high`.
- `grounding` (string array, optional): Enable Google Search grounding: `["web_search"]`, `["image_search"]`, or both (`["web_search", "image_search"]`).
- `background` (string, optional, Nano Banana 3): Background mode via the Interactions API: `auto`, `opaque`, or `transparent` for RGBA PNG cutouts (forces `output_mime_type` to `image/png`).
- `task` (string, optional, Nano Banana 3): Specialized task via the Interactions API: `upscale` for direct `2K`/`4K`/`8K` upsampling, or `svg_layering` for editable layered `.svg` plus a preview `.png`.
- `base_image` (string, optional, Nano Banana 3): Local path or `gs://` URI for an opaque base image used in binary mask editing via the Interactions API. Must be paired with `mask_image` of matching pixel dimensions.
- `mask_image` (string, optional, Nano Banana 3): Local path or `gs://` URI for a lossless PNG binary mask (`white` = edit, `black` = keep) matching the pixel dimensions of `base_image`.
- `store_interaction` (boolean, optional, Nano Banana 3): Persists the interaction server-side for 7 days and returns an `Interaction ID` for multi-turn editing.
- `previous_interaction_id` (string, optional, Nano Banana 3): Chains a follow-up edit turn onto a prior stored interaction ID without resending image bytes.
- `output_directory` (string, optional): Local directory to save any generated image(s) to. When neither `output_directory` nor `gcs_bucket_uri` is set, raster image(s) are returned in the response as base64 `image` content; editable `image/svg+xml` outputs from `task="svg_layering"` are omitted inline with a note (their companion preview PNG is still returned inline).
- `gcs_bucket_uri` (string, optional): GCS URI prefix to store any generated images. Falls back to `GENMEDIA_BUCKET/gemini_outputs/` if set.
- `output_filename` (string, optional): Base name for the output(s), e.g. `hero.png`. The extension is forced to the true output type (`.svg` and `.png` extensions are preserved cleanly for `task="svg_layering"`) and, when more than one image is generated, a `_1..n` suffix is inserted before the extension. Applied identically to local files and GCS objects. See [Naming Outputs](../README.md#naming-outputs-output_filename).

When `gcs_bucket_uri` (or `GENMEDIA_BUCKET`) is set, `gemini_image_generation` and `gemini_audio_tts` append one MCP `resource_link` content item per uploaded artifact (`uri` = the `gs://` URI, plus `name`, `mimeType`, and `description`); the text summary is unchanged. See [Resource Links for GCS Outputs](../README.md#resource-links-for-gcs-outputs).

### `gemini_audio_tts`

Synthesizes speech with Gemini TTS. The request format depends on the model family:

| | Gemini 3.8 (`gemini-3.8-flash-lite-tts` default, `gemini-3.8-flash-tts`) | Gemini 3.1 / 2.5 (`gemini-3.1-flash-tts-preview`, `gemini-2.5-*-tts`) |
|---|---|---|
| API | Vertex AI `generateContent`, always in the `global` location (independent of `LOCATION`) | Cloud Text-to-Speech API |
| `text` | Verbatim transcript; instructions or speaker names written into it may be spoken | Transcript |
| `prompt` | Short turn-level style, sent as `speechMetadata.style` | Natural-language style instructions (Cloud TTS `prompt` field) |
| Inline tags | `<sigh>`, `<laugh>`, `<short pause>`, ... | `[sigh]`, `[laughing]`, `[short pause]`, ... |
| Voices | 30 prebuilt, Extended Voice Library IDs, designed/replicated `voice_...` IDs | 30 prebuilt |
| Multi-speaker | `turns` + `speakers` (exactly 2) | Not supported |
| Max `text` | 4,000 characters | 800 characters |
| Encodings | `LINEAR16` (WAV), `PCM`, `MULAW`, `ALAW` | `LINEAR16`, `MP3`, `OGG_OPUS`, `MULAW`, `ALAW`, `PCM`, `M4A` |

The result text includes **prompt advisories** when the input uses a pattern that misbehaves on the selected model. Examples: "Say the following ...:" preambles, `Take 1` markers, `Name:` prefixes, square-bracket or style tags such as `[whispering]` on 3.8, and long styles. The input itself is never rewritten. See the [`genmedia-voice-director` skill](../../skills/genmedia-voice-director/references/model-differences.md) for prompting guidance.

**Parameters:**

- `text` (string): The transcript to synthesize. Required unless `turns` is provided.
- `prompt` (string, optional): Delivery direction (see table).
- `voice_name` (string, optional): Defaults to `Callirrhoe`. On 3.8, also accepts library and custom voice IDs. Use `list_gemini_voices` to discover voices.
- `model_name` (string, optional): Defaults to `gemini-3.8-flash-lite-tts`.
- `turns` (array, optional, 3.8 only): `[{speaker, text, style?}]` dialogue turns. Listener backchannels can be written inline as `|oh really?|`.
- `speakers` (array, optional, 3.8 only): exactly two `[{name, voice}]` entries used by `turns`.
- `language_code` (string, optional): 3.8 detects the language automatically. Older models default to `en-US`.
- `audio_encoding` (string, optional): Defaults to `LINEAR16` (WAV).
- `output_directory` (string, optional): Local directory to save the generated audio file to.
- `gcs_bucket_uri` (string, optional): GCS URI prefix to store the synthesized audio (e.g. `your-bucket/audio/`). Falls back to `GENMEDIA_BUCKET/gemini_tts_outputs/` if set. Emits an MCP `resource_link` for the uploaded `gs://` URI.
- `output_filename` (string, optional): Full base name for the output file, e.g. `greeting.wav`. The extension is forced to match `audio_encoding`. Takes precedence over `output_filename_prefix` (which only supplies a prefix). See [Naming Outputs](../README.md#naming-outputs-output_filename).
- `output_filename_prefix` (string, optional): **Deprecated — prefer `output_filename`.** Still accepted for backward compatibility.

### `gemini_transcribe`

Transcribes a pre-recorded audio file to text using Google's **Gemini 3.5 Transcribe** model in **synchronous mode** (the `generate_content` path on `gemini-3.5-transcribe-preview`, *not* the live/streaming API). Audio must be ≤ 15 minutes (shorter when diarization or timestamps are enabled).

**Parameters:**

- `input_audio` (string, required): The audio to transcribe — either a local file path or a `gs://` URI. Supported formats include WAV, MP3, OGG/Opus, FLAC, M4A/AAC, AIFF, AMR, WEBM, and PCM.
- `mime_type` (string, optional): The MIME type of the audio (e.g. `audio/wav`, `audio/mpeg`, `audio/ogg`). Inferred from the file extension when omitted. Note: `.m4a`, `.mp4`, and `.aac` all infer `audio/mp4` — a `.mp4` container is treated as audio here, so for a video `.mp4` whose audio track you want transcribed, either extract the audio first or pass `mime_type` explicitly.
- `model` (string, optional): The transcription model. Defaults to `gemini-3.5-transcribe-preview`.
- `language_codes` (string array, optional): BCP-47 language hints (e.g. `["en-US", "es-ES"]`). Omit for automatic language detection.
- `custom_vocabulary` (string array, optional): Up to 1000 phrases (brand names, proper nouns, domain terms) that bias recognition. Most reliable when `language_codes` is also set.
- `enable_diarization` (boolean, optional): Label individual speakers (up to 8). Incompatible with `smart_formatting`.
- `enable_word_timestamps` (boolean, optional): Return word-level start/end offsets. Incompatible with `smart_formatting`.
- `smart_formatting` (boolean, optional): Use SMART mode — filler-word removal, light grammatical cleanup, and automatic formatting. Incompatible with `enable_diarization` and `enable_word_timestamps`.
- `output_directory` (string, optional): Local directory to save the transcription result (JSON) to. When omitted, the transcript is returned in the response only.
- `gcs_bucket_uri` (string, optional): GCS URI prefix to store the transcription result (JSON), e.g. `your-bucket/transcripts/`.
- `output_filename` (string, optional): Base name for the saved transcript. The extension is forced to `.json`. See [Naming Outputs](../README.md#naming-outputs-output_filename).

The plain transcript is always returned as the first text content item. When speaker diarization or word-level timestamps are requested, a second text content item carries the full structured result as JSON (transcript, per-segment speaker labels, and word timings).

> **Note:** Gemini 3.5 Transcribe is served only in the `global` location. `mcp-gemini-go` already defaults to `global`; leave `LOCATION`/`GOOGLE_CLOUD_LOCATION` unset (or set to `global`) for transcription to work.

### `list_gemini_voices`

With no arguments, lists the 30 prebuilt voices, which are valid for every Gemini TTS model.

With any of `search` (matches display name and description), `language_code` (prefix, e.g. `en-AU`), `accent` (substring of the accent label, e.g. `Dublin`, `Winchester`), `voice_types` (`prebuilt`, `prompted`, `replicated`) or `limit`, it queries the Vertex AI Voices API (`v1beta1`, `global`). That returns Extended Voice Library voices and voices designed or replicated in the project, with accent, gender, pitch and persona metadata. These IDs work only with Gemini 3.8 models. With user ADC credentials, the project in `GOOGLE_CLOUD_PROJECT` is sent as the quota project.

## Resources

### `gemini://language_codes`

Provides a list of supported languages and their BCP-47 codes. Currently, only `en-US` is supported.

## Environment Variable Configuration

The tool utilizes the following environment variables:

*   `GOOGLE_CLOUD_PROJECT` (string): **Required**. Your Google Cloud Project ID.
    *   **Override**: You can override this globally for this specific server by setting `GEMINI_PROJECT_ID`.
*   `GOOGLE_CLOUD_LOCATION` (string): The preferred Google Cloud location/region for Vertex AI services. `gemini-nano-banana-3` and Gemini 3.5 Transcribe are served on the `global` endpoint only.
    *   Default: `"global"`
    *   **Fallback**: `LOCATION` is also supported as a fallback for `GOOGLE_CLOUD_LOCATION`.
    *   **Override**: You can override this globally for this specific server by setting `GEMINI_LOCATION`.
*   `ALLOW_UNSAFE_MODELS` (boolean): Optional (`true`/`false`). Allows users to bypass strict local model constraint validation, enabling them to test experimental or pre-release model strings that are not yet hardcoded in the registry.
    *   Default: `false`
*   `ENABLE_OPTIONAL_HEADER_CAPTURE` (boolean): Optional (`true`/`false`). Intended for internal debugging. When set to `true`, the server intercepts API requests and injects the raw ADC Bearer token to capture and surface the `x-goog-sherlog-link` header in the tool output. This feature is supported for Gemini.
    *   Default: `false`

## Example Usage

### Generating an Image

```bash
export GOOGLE_CLOUD_PROJECT=your-gcp-project

mcptools call gemini_image_generation \
  --params '{"prompt": "a picture of a cat sitting on a table", "output_directory": "./output"}' \
  mcp-gemini-go
```

### Generating Audio

First, ensure the `GOOGLE_CLOUD_PROJECT` environment variable is set. Then, you can call the `gemini_audio_tts` tool. The following example generates an audio file and saves it to a local directory named `tts_output`.

```bash
export GOOGLE_CLOUD_PROJECT=$(gcloud config get-value project)

mcptools call gemini_audio_tts \
  --params '{"text": "Hello, this is a test of the Gemini Text-to-Speech API.", "output_directory": "./tts_output"}' \
  mcp-gemini-go
```

### Testing Direct Audio Output (Advanced)

If you want to test the direct audio output without saving to a file via the `output_directory` parameter, you can send a raw JSON-RPC request to the server. This is necessary because the `mcptools` client does not support rendering audio content to the terminal.

The following command pipes a `tools/call` request to the server, parses the JSON response with `jq` to extract the base64-encoded audio data, decodes it, and saves it to a local file.

```bash
echo '{"jsonrpc":"2.0","method":"tools/call","id":1,"params":{"name":"gemini_audio_tts","arguments":{"text":"This is a direct JSON-RPC output test."}}}' | \
mcp-gemini-go | \
jq -r '.result.content[] | select(.type == "audio") | .data' | \
base64 --decode > test_direct_jsonrpc.wav
```
