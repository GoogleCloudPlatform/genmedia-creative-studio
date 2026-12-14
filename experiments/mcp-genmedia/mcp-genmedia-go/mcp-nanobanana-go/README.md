# `mcp-nanobanana-go` MCP Server

This server provides an MCP interface to Google's NanoBanana (Gemini Image) models, allowing for multimodal content generation.

## Tools

### `nanobanana_image_generation`

Generates content (text and/or images) based on a multimodal prompt.

**Parameters:**

- `prompt` (string, required unless `task="upscale"` with an input image): The text prompt for content generation or editing.
- `model` (string, optional): The specific NanoBanana (Gemini Image) model to use. Defaults to `gemini-nano-banana-3` (aliases: `Nano Banana 3`, `nano-banana-3`; `global` endpoint only). Other supported models include `gemini-nano-banana-2.1` (Nano Banana 2.1), `gemini-3.1-flash-image` (Nano Banana 2), `gemini-3.1-flash-lite-image` (Nano Banana 2 Lite), and `gemini-3-pro-image` (Nano Banana Pro). See `../mcp-common/models.go` for the full registry and constraints.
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
- `output_directory` (string, optional): Local directory to save any generated image(s) to. When neither `output_directory` nor `gcs_bucket_uri` (or `GENMEDIA_BUCKET`) is set, raster image(s) are returned in the response as base64 `image` content; editable `image/svg+xml` outputs from `task="svg_layering"` are omitted inline with a note (their companion preview PNG is still returned inline).
- `gcs_bucket_uri` (string, optional): GCS URI prefix to store any generated images.
- `output_filename` (string, optional): Base name for the output(s), e.g. `hero.png`. The extension is forced to the true output type (`.svg` and `.png` extensions are preserved cleanly for `task="svg_layering"`) and, when more than one image is generated, a `_1..n` suffix is inserted before the extension. Applied identically to local files and GCS objects. See [Naming Outputs](../README.md#naming-outputs-output_filename).
- `seed` (number, optional): Non-negative integer seed for best-effort reproducible image generation. Not supported by `gemini-nano-banana-2.1` or `gemini-nano-banana-3` (those models reject `seed`, so any supplied seed is ignored for them).




## Environment Variable Configuration

The tool utilizes the following environment variables:

*   `GOOGLE_CLOUD_PROJECT` (string): **Required**. Your Google Cloud Project ID.
    *   **Override**: You can override this globally for this specific server by setting `NANOBANANA_PROJECT_ID`.
*   `GOOGLE_CLOUD_LOCATION` (string): The preferred Google Cloud location/region for Vertex AI services. `gemini-nano-banana-3` is served on the `global` endpoint only.
    *   Default: `"global"`
    *   **Fallback**: `LOCATION` is also supported as a fallback for `GOOGLE_CLOUD_LOCATION`.
    *   **Override**: You can override this globally for this specific server by setting `NANOBANANA_LOCATION`.
*   `ALLOW_UNSAFE_MODELS` (boolean): Optional (`true`/`false`). Allows users to bypass strict local model constraint validation, enabling them to test experimental or pre-release model strings that are not yet hardcoded in the registry.
    *   Default: `false`
*   `ENABLE_OPTIONAL_HEADER_CAPTURE` (boolean): Optional (`true`/`false`). Intended for internal debugging. When set to `true`, the server intercepts API requests and injects the raw ADC Bearer token to capture and surface the `x-goog-sherlog-link` header in the tool output. This feature is supported for NanoBanana.
    *   Default: `false`
*   `GENMEDIA_BUCKET` (string): Optional. Bucket name (no `gs://` prefix) used as the **fallback** destination for generated images when the `gcs_bucket_uri` parameter is not passed. Images are written under `<bucket>/nanobanana_outputs/`.
*   `NANOBANANA_SIGNED_URL_EXPIRY_HOURS` (integer): Optional. Validity, in hours, of the V4 signed HTTPS URLs returned alongside each uploaded image.
    *   Default: `24`
    *   Values are clamped to `168` (7 days, the V4 maximum).
    *   Set to `0` to disable signed-URL generation entirely (the `gs://` URI is still returned).

## Saving to Google Cloud Storage

When `gcs_bucket_uri` (or the `GENMEDIA_BUCKET` fallback) is set, the tool uploads each generated image to GCS, returns the `gs://` URI, and additionally returns a **V4-signed HTTPS URL** so MCP clients can display the image without the bucket being public. This is useful for remote/containerized deployments (SSE bridge, Cloud Run) where no retrievable local directory exists.

On the GCS path the tool also appends one MCP `resource_link` content item per uploaded image (`uri` = the `gs://` URI, with the object `name`, `mimeType`, and a 1-based `description`). The text summary is unchanged. See [Resource Links for GCS Outputs](../README.md#resource-links-for-gcs-outputs).

### Signed URLs — credentials

Generating a signed URL requires an RSA signer:

*   With a **service-account JSON key** (`GOOGLE_APPLICATION_CREDENTIALS`), signing is done locally — no extra IAM required.
*   Under **Application Default Credentials without a private key** (the normal Cloud Run / GKE / metadata-server case), the tool signs via the IAM `signBlob` API. This requires the **runtime service account to hold `roles/iam.serviceAccountTokenCreator` on itself** (which grants `iam.serviceAccounts.signBlob`):

    ```bash
    gcloud iam service-accounts add-iam-policy-binding RUNTIME_SA_EMAIL \
      --member="serviceAccount:RUNTIME_SA_EMAIL" \
      --role="roles/iam.serviceAccountTokenCreator"
    ```

*   **If this permission is absent, signing is skipped (non-fatal): the upload still succeeds and the `gs://` URI is still returned — only the HTTPS signed link is omitted.**

## Example Usage

### Generating an Image

```bash
export GOOGLE_CLOUD_PROJECT=your-gcp-project

mcptools call nanobanana_image_generation \
  --params '{"prompt": "a picture of a cat sitting on a table", "output_directory": "./output"}' \
  mcp-nanobanana-go
```
