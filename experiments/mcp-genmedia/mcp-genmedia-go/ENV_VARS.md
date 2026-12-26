# Environment Variables

This document lists environment variables used by the MCP servers in this repository.

| Variable | Required | Description | Default | Servers |
| :--- | :--- | :--- | :--- | :--- |
| `GOOGLE_CLOUD_PROJECT` | Yes | The primary Google Cloud Project ID used for API calls and GCS operations. | None | All |
| `PROJECT_ID` | Fallback | Legacy fallback for `GOOGLE_CLOUD_PROJECT`. | None | All |
| `<PREFIX>_PROJECT_ID` | No | Server-specific override for `GOOGLE_CLOUD_PROJECT` (e.g., `VEO_PROJECT_ID`, `LYRIA_PROJECT_ID`). | None | All |
| `GOOGLE_CLOUD_LOCATION` | No | The preferred Google Cloud location/region for Vertex AI services (e.g., `us-central1`, `europe-west2`). | `us-central1`* | All |
| `LOCATION` | Fallback | Fallback for `GOOGLE_CLOUD_LOCATION`. | `us-central1`* | All |
| `<PREFIX>_LOCATION` | No | Server-specific override for location (e.g., `CHIRP3_LOCATION=eu`). | None | All |
| `ALLOW_UNSAFE_MODELS` | No | Optional (`true`/`false`). Allows users to bypass strict local model constraint validation to test experimental or pre-release model strings. | `false` | Veo, Gemini, NanoBanana, Lyria |
| `ENABLE_OPTIONAL_HEADER_CAPTURE` | No | Optional (`true`/`false`). Intended for internal debugging. Injects raw Bearer token to capture `x-goog-sherlog-link`. | `false` | Gemini, NanoBanana, Lyria |
| `GENMEDIA_BUCKET` | No | A default GCS bucket to use for outputs if one isn't specified in a tool request. Default subfolders: `<bucket>/nanobanana_outputs/`, `<bucket>/omni_outputs/`, `<bucket>/veo_outputs/`, `<bucket>/gemini_outputs/`, `<bucket>/gemini_tts_outputs/`, `<bucket>/chirp3_outputs/`, `<bucket>/transcribe_outputs/`. | None | All |
| `NANOBANANA_SIGNED_URL_EXPIRY_HOURS` | No | Validity (hours) of the V4 signed HTTPS URL returned for each uploaded image. Clamped to `168` (V4 max); `0` disables signed-URL generation (the `gs://` URI is still returned). Signing under ADC without a private key needs `roles/iam.serviceAccountTokenCreator` on the runtime SA (non-fatal if absent). | `24` | NanoBanana |
| `OMNI_SIGNED_URL_EXPIRY_HOURS` | No | Validity (hours) of the V4 signed HTTPS URL returned for each uploaded video. Clamped to `168` (V4 max); `0` disables signed-URL generation (the `gs://` URI is still returned). Signing under ADC without a private key needs `roles/iam.serviceAccountTokenCreator` on the runtime SA (non-fatal if absent). | `24` | Omni |
| `VERTEX_API_ENDPOINT` | No | Overrides the Base URL of the Vertex AI client for testing against staging, preview, or sandbox environments. | None | Veo, Gemini, NanoBanana, Lyria |
| `GCS_DOWNLOAD_TIMEOUT` | No | Timeout for GCS download/streaming operations. Accepts Go duration strings (e.g. `"30s"`, `"5m"`). | `5m` | All |
| `MCP_OUTPUT_ROOT` | No | Confinement root for local output writes (`output_directory` / `local_path`). Accepts relative paths and canonical absolute paths strictly contained inside this directory; rejects out-of-root paths, `..` segments, and escaping symlinks. | Working directory (`cwd`) | All |
| `MCP_INPUT_ROOT` | No | Optional confinement root for caller-supplied local input files. Required to enable local file inputs on network transports (`http`, `sse`); also enforced on `stdio` when set. | None | All |
| `MCP_CUSTOM_PATH` | No | Overrides the system `PATH` for `ffmpeg` and `ffprobe` tool executions. | None | AVTool |
| `PORT` | No | Specifies the port for the `http` transport. | `8080` | All |
| `OTEL_ENABLED` | No | Enables OpenTelemetry tracing when set to `true`. | `false` | All |

*\*Note: `mcp-chirp3-go` automatically maps `us-central1` to `us` (`us-texttospeech.googleapis.com:443`), and falls back to `global` for any other unsupported region.*
