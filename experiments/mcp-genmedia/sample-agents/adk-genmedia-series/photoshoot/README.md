# Photoshoot — your first genmedia agent

> **Series template.** This README is the reusable per-agent template for the
> whole series. Every later agent copies these eight sections in this order and
> swaps in its own specifics: **What you'll build · What you'll learn ·
> Prerequisites · Run it · How it works · The gotcha this teaches · See also ·
> Next in the series.**

## What you'll build

A photographer agent. You give it a sentence — *"a corgi in a tiny chef's
hat"* — and it turns that into a richly art-directed image, saves the file, and
tells you exactly where the file is. It's the smallest useful genmedia agent:
one ADK agent, one image tool.

## What you'll learn

**The one new ADK concept: an agent is an `LlmAgent` + one `MCPToolset`, and you
narrow its tool surface with `tool_filter`.** That's the whole shape. You'll also
meet the pattern the rest of the series is built on: the model *reasons* (here,
it art-directs your prompt) and the agent *verifies* the result (it confirms the
file exists) — the agent is never just a pass-through to the tool.

## Prerequisites

- **Python ≥ 3.13** and [`uv`](https://docs.astral.sh/uv/).
- **The genmedia MCP suite ≥ v3.18.1, installed on your `PATH`.** This agent
  calls `mcp-nanobanana-go`. Install it from the suite's
  [`install.sh`](../../../mcp-genmedia-go/install.sh); confirm it's reachable:
  ```bash
  which mcp-nanobanana-go
  ```
- **A Google Cloud project with Vertex AI enabled**, and application-default
  credentials (`gcloud auth application-default login`).
- **Environment variables** — copy `.env.example` to `.env` and fill in:
  - `GOOGLE_CLOUD_PROJECT` — your project id.
  - `GOOGLE_CLOUD_LOCATION="global"` — `gemini-3.8-flash` is served globally.
  - `GOOGLE_GENAI_USE_VERTEXAI="True"` — use the Vertex backend.
  - `GENMEDIA_BUCKET` — a bucket name (no `gs://`) for GCS-mode output. Optional
    if you only use local output.
- **ffmpeg:** not needed for Photoshoot. (Later audio/video agents need it.)

## Run it

```bash
cp .env.example .env      # then edit .env with your values
uv sync                   # create the venv and install google-adk[gcp,mcp]
source .venv/bin/activate
adk web                   # open the printed URL, pick the "photoshoot" agent
```

Try this sample prompt:

> Photograph a lone red umbrella on a rain-slicked Tokyo street at night, save it locally.

The agent will art-direct the prompt, generate the image into `./output/`, and
report the saved file path. To try GCS instead:

> Same shot, but in 16:9 and save it to my GCS bucket.

## How it works

The entire agent is `photoshoot/agent.py`. Annotated:

```python
MODEL = "gemini-3.8-flash"            # one constant; change it to a model you have

server_env = dict(os.environ)         # forward the environment to the server...
if project_id:
    server_env["PROJECT_ID"] = project_id   # ...adding PROJECT_ID only when set

nanobanana = MCPToolset(              # one MCP server, wired over stdio
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="mcp-nanobanana-go",              # the PATH-installed binary
            env=server_env,
        ),
        timeout=120,
    ),
    tool_filter=["nanobanana_image_generation"],      # expose exactly one tool
)

root_agent = LlmAgent(                # the agent ADK's `adk web` discovers
    model=MODEL,
    name="photoshoot",
    instruction=INSTRUCTION,          # the art-direction + verify recipe
    tools=[nanobanana],
)
```

The `INSTRUCTION` is where the value lives. It tells Gemini to (1) expand your
terse idea into a real image prompt — composition, lens, light, mood — (2) call
`nanobanana_image_generation` with the right parameters and **exactly one**
output mode, and (3) **verify the artifact exists** before reporting success.

## The gotcha this teaches

**Verify by existence — never trust a resource link.** A genmedia tool returning
successfully does *not* mean you have an image. Two traps:

1. **No output destination = nothing persisted.** `nanobanana_image_generation`
   only persists the image if you pass `output_directory` (local) **or**
   `gcs_bucket_uri` (GCS), or have `GENMEDIA_BUCKET` set as a fallback. With
   none of those, nothing is saved to disk or GCS and the image only comes back
   inline in the tool response. The agent always passes one mode explicitly.
2. **Don't believe the response — check the destination.** The agent reports the
   concrete saved path (local) or `gs://` URI (GCS), and for GCS you confirm with
   `gcloud storage ls`. It never claims an image from a raw resource link or
   assumed inline data.

This verify-by-existence discipline is reused by every agent in the series, so
learn it here where there's only one tool to reason about.

> **Two strengths of "verified", and which one you get.** A crawl agent wires
> only its generation tool — it has *no* filesystem- or GCS-listing tool — so it
> can't independently list the artifact. What it does is **trust the tool's
> persisted-path report**: nanobanana emits the saved path / `gs://` URI only
> *after* the bytes are actually written, so relaying that path (and telling you
> the `gcloud storage ls` to run) is honest verification for this tier. That is
> weaker than **true verify-by-listing**, where an agent with a listing tool
> confirms the object out-of-band. The distinction matters downstream: the video
> agent returns a `resource_link` that is *not* proof of persistence, so "the
> tool returned a link" must never be trusted — you verify by listing the
> destination.

> **Naming note:** nanobanana uses `gcs_bucket_uri` for GCS output and
> `output_directory` for local — but other genmedia servers spell these
> differently (`bucket`, `output_gcs_bucket`, `local_path`, …). When you build a
> multi-server agent later, see [`../NAMING.md`](../NAMING.md) for the crosswalk.

## See also

- **The `genmedia-image-artist` skill** —
  [`experiments/mcp-genmedia/skills/genmedia-image-artist/SKILL.md`](../../../skills/genmedia-image-artist/SKILL.md).
  Same nanobanana image craft (narrative prompts, cinematic control, multimodal
  refinement), expressed as an agent **skill** instead of an ADK agent. Read it
  for deeper prompting technique; this Photoshoot agent is the ADK-runnable
  surface of the same idea.

## Next in the series

Head back to the [series overview](../README.md), or jump to **[Director /
Videographer](../director-videographer/)** — one agent, one tool, but this time
video, where the "verify by existence" habit you just learned becomes mandatory
(Veo always returns a resource link you must verify by *listing* the
destination).
