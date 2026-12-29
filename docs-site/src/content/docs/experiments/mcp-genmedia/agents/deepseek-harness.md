---
title: "MCP Servers for Genmedia x DeepSeek Harness (dsh)"
---

Use the Google Cloud AI GenMedia MCP servers with the DeepSeek harness ([deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/user/guide/mcp-memory.md), `dsh`), a Cordis "everything is a plugin" harness in developer preview. It supports MCP servers (stdio and streamable-http) through its first-party plugin `@deepseek-ai/dsh-mcp-client`. Launch them via local binaries ([Installation](../index.md)) or Official MCP Registry Docker OCI images (`ghcr.io/googlecloudplatform/genmedia-*`).

This is a developer preview, so expect breaking changes.

Add the servers as a Cordis `- insert:` operation in a patch file (`$DSH_HOME/cordis.patch.yml`, where `$DSH_HOME` defaults to `~/.dsh`), or apply a patch ad hoc with `dsh web --patch <file>`. New rows must go under `- insert:`; a bare top-level row is the override-by-id form and will not register a new server.

## Quickstart with `configure-client.sh`

```bash
# Generate Cordis patch YAML (Docker OCI mode)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client dsh --mode docker \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET > ~/.dsh/cordis.patch.yml

# Or local binary mode
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client dsh --mode binary \
  --project YOUR_GOOGLE_CLOUD_PROJECT_ID \
  --bucket gs://YOUR_GENMEDIA_BUCKET > ~/.dsh/cordis.patch.yml
```

## Cordis patch YAML (`~/.dsh/cordis.patch.yml`)

```yaml
- insert:
    - id: genmedia-veo
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: genmedia-veo
        transport: stdio
        command: mcp-veo-go
        args: []
        cwd: !!js process.cwd()
        toolCallTimeoutMs: 300000
        env:
          GOOGLE_CLOUD_PROJECT: YOUR_GOOGLE_CLOUD_PROJECT_ID
          GENMEDIA_BUCKET: gs://YOUR_GENMEDIA_BUCKET
    - id: genmedia-nanobanana
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: genmedia-nanobanana
        transport: stdio
        command: docker
        args:
          - "run"
          - "-i"
          - "--rm"
          - "-e"
          - "GOOGLE_CLOUD_PROJECT"
          - "-e"
          - "GENMEDIA_BUCKET"
          - "-e"
          - "GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json"
          - "-v"
          - "/path/to/application_default_credentials.json:/creds/adc.json:ro"
          - "ghcr.io/googlecloudplatform/genmedia-nanobanana:latest"
        cwd: !!js process.cwd()
        env:
          GOOGLE_CLOUD_PROJECT: YOUR_GOOGLE_CLOUD_PROJECT_ID
          GENMEDIA_BUCKET: gs://YOUR_GENMEDIA_BUCKET
```

Tools appear as `mcp__<serverName>__<tool>`. Add the remaining servers (`gemini-omni`, `lyria`, `gemini`, `gemini-transcribe`, `chirp3`, and optional `avtool` in binary mode) the same way, as additional list items under the same `- insert:` operation. Use `toolCallTimeoutMs` (milliseconds, default 60000) to raise the per-tool timeout for long jobs like Veo and Gemini Omni.

> **Important:** The dsh stdio bridge strips ambient variables whose names look like credentials, and all `DSH_*` variables, before launching the child process. You MUST put `GOOGLE_CLOUD_PROJECT`, `GENMEDIA_BUCKET`, and any credential path in the entry's `config.env` rather than relying on your shell environment.

## Agent Skills

dsh has native `SKILL.md` discovery via `@deepseek-ai/dsh-skill-filesystem`, which scans top-level roots including `~/.agents/skills`, `~/.dsh/skills`, and the project's `.agents/skills` and `.dsh/skills`. Each skill directory must sit directly at one of those roots (for example `~/.agents/skills/genmedia-image/SKILL.md`); dsh does not discover skills nested deeper. Install GenMedia skills via `npx skills add GoogleCloudPlatform/genmedia-creative-studio` or copy each skill directory directly into `~/.agents/skills/`.

## Authentication

The GenMedia MCP servers call Google Cloud AI APIs from the server process, so each needs Google Cloud Application Default Credentials (ADC) and a project ID. For dsh, set these in the entry's `config.env`, not your shell:

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project)"
```

For service accounts, set `GOOGLE_APPLICATION_CREDENTIALS` to the key file path (again, in `config.env` for dsh). `GENMEDIA_BUCKET` (a `gs://` URI) is optional and sets the default GCS output destination. Long-running models like Veo and Gemini Omni need a raised per-tool timeout.
