# GenMedia Creative Studio | Google Cloud AI

[![Python Tests CI](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/actions/workflows/python-tests.yml/badge.svg)](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/actions/workflows/python-tests.yml)
[![MCP GenMedia Go CI](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/actions/workflows/mcp-genmedia-go.yml/badge.svg)](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/actions/workflows/mcp-genmedia-go.yml)
[![Official MCP Registry](https://img.shields.io/badge/MCP_Registry-7_Servers-4285F4)](https://registry.modelcontextprotocol.io/v0/servers?search=GoogleCloudPlatform/genmedia)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.14+](https://img.shields.io/badge/python-3.14+-blue.svg)](pyproject.toml)

**GenMedia Creative Studio** is a generative media studio for Google Cloud AI — uniting an **interactive web studio** (built on [Mesop](https://mesop-dev.github.io/mesop/) and FastAPI) and an **Agent Tools palette** (Official MCP Registry servers, Agent Skills, and Agent Plugins) across Gemini, Gemini Omni, Veo, Nano Banana 🍌, Lyria, Gemini TTS, and Chirp 3.

> ###### _This is not an officially supported Google product. This project is not eligible for the [Google Open Source Software Vulnerability Rewards Program](https://bughunters.google.com/open-source-security). This project is intended for demonstration purposes only. It is not intended for use in a production environment._

## Two Ways to Use the Studio

| Pillar | What's Included | Fastest Start |
| :--- | :--- | :--- |
| **🤖 GMCS Agent Tools** ([`agent-tools/`](agent-tools/), [`experiments/mcp-genmedia/`](experiments/mcp-genmedia/)) | 7 Official MCP Registry servers (`ghcr.io/googlecloudplatform/genmedia-*`), 11 cross-harness Agent Skills ([`agentskills.io`](https://agentskills.io)), Claude Code Agent Plugin, & 9-harness config generator | `claude plugin marketplace add GoogleCloudPlatform/genmedia-creative-studio` or `npx skills add GoogleCloudPlatform/genmedia-creative-studio` |
| **🎨 Creative Studio Web App** (root Mesop/FastAPI app) | Interactive browser studio for video, image, music, speech, multi-step creative workflows (Storyboarder, Shop the Look, VTO, Interior Design), shared Asset Library, & OSCAL compliance | `uv sync && uv run main.py` (or Terraform + IAP on Cloud Run / GKE) |

> [!NOTE]
> **Repository Layout Transition:** We are evolving this repository into a dual-pillar layout that gives **GMCS Agent Tools** and the **Creative Studio Web App** equal top-level footing. [`agent-tools/`](agent-tools/) is now at the repository root (with [`experiments/agent_tools/`](experiments/agent_tools/README.md) kept as a transition placeholder during our soak window), and Go MCP server source remains at [`experiments/mcp-genmedia/mcp-genmedia-go/`](experiments/mcp-genmedia/mcp-genmedia-go/) so Go module import paths and release URLs stay unbroken. After a soak period, we plan to organize the standalone web application under `./creative-studio-app/` — advance notice will be posted here and on the [Documentation Hub](https://googlecloudplatform.github.io/genmedia-creative-studio/) before any breaking path changes.

![GenMedia Creative Studio Home](https://github.com/user-attachments/assets/da5ad223-aa6e-413c-b36e-5d63e5d5b758)

![GenMedia Creative Studio Workflows](https://github.com/user-attachments/assets/61977f3c-dbb6-4002-b8c0-77d57aa03cce)

## Table of Contents

- [Two Ways to Use the Studio](#two-ways-to-use-the-studio)
- [GMCS Agent Tools Quick Start](#gmcs-agent-tools-quick-start)
- [Creative Studio Web App Overview](#creative-studio-web-app-overview)
- [Web App Quick Start](#web-app-quick-start)
- [Local Development & Smoke Testing](#local-development--smoke-testing)
- [Deploying to Google Cloud](#deploying-to-google-cloud)
- [Documentation Hub](#documentation-hub)
- [Experiments & Archive](#experiments--archive)
- [Contributing](#contributing)
- [Licensing](#licensing)
- [Disclaimer](#disclaimer)

---

## GMCS Agent Tools Quick Start

Give AI coding agents and harnesses direct access to Google Cloud AI generative media APIs (**Nano Banana**, **Gemini Omni**, **Veo**, **Lyria**, **Gemini multimodal/TTS**, **Gemini Transcribe**, **Chirp 3 HD**, plus optional local **AVTool**). All tools authenticate via Google Cloud Application Default Credentials (`gcloud auth application-default login`) and `GOOGLE_CLOUD_PROJECT`.

### 1. One-Command Agent Plugin (Claude Code & Agent Plugins v1.0.0)

Install all **7 published Official MCP Registry servers** plus **6 bundled creative workflow skills** directly from GitHub — no clone required:

```bash
claude plugin marketplace add GoogleCloudPlatform/genmedia-creative-studio
claude plugin install genmedia@genmedia-creative-studio
```

See [`agent-tools/plugins/genmedia/README.md`](agent-tools/plugins/genmedia/README.md) for SHA-256 verification and launcher details.

### 2. Official MCP Registry Docker OCI Images & 9-Harness Config Generator

All 7 core servers are published as multi-arch (`linux/amd64`, `linux/arm64`) STDIO containers on GHCR (`ghcr.io/googlecloudplatform/genmedia-*`) and listed in the [Official MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=GoogleCloudPlatform/genmedia). Generate ready-to-paste JSON, TOML, YAML, or native CLI commands for **Claude Code, OpenAI Codex, Opencode, Pi, Rovo CLI, Hermes, DeepSeek Harness (`dsh`), Gemini CLI, and Antigravity**:

```bash
# Docker OCI mode (no Go toolchain needed)
./experiments/mcp-genmedia/mcp-genmedia-go/configure-client.sh \
  --client codex --mode docker --project "$(gcloud config get-value project)"

# Or install pre-compiled Go release binaries (includes optional mcp-avtool-go)
curl -sL https://raw.githubusercontent.com/GoogleCloudPlatform/genmedia-creative-studio/main/experiments/mcp-genmedia/mcp-genmedia-go/install-online.sh | bash
```

### 3. Cross-Harness Agent Skills (`npx skills add`)

Install domain workflow skills (`genmedia-producer`, `genmedia-image-artist`, `genmedia-video-editor`, `genmedia-audio-engineer`, `genmedia-voice-director`, `story-generator`, and more) across any [`agentskills.io`](https://agentskills.io)-compatible harness:

```bash
npx skills add GoogleCloudPlatform/genmedia-creative-studio --list
npx skills add GoogleCloudPlatform/genmedia-creative-studio --skill genmedia-producer --skill genmedia-image-artist
```

Explore full per-harness guides (Claude Code, Codex, Opencode, Pi, Rovo CLI, Hermes, DeepSeek, Gemini CLI, Antigravity) in the **[Agent Tools & MCP Documentation](https://googlecloudplatform.github.io/genmedia-creative-studio/experiments/agent-tools/)**.

---

## Creative Studio Web App Overview

> **Browser Compatibility:** For the best experience, we recommend using Google Chrome. Some features may not work as expected on other browsers, such as Safari or Firefox.

The interactive web studio showcases Google Cloud AI's generative media models — Gemini Omni, Veo, Gemini Image Generation (Nano Banana), Lyria, Gemini TTS, Chirp 3 HD, and Gemini Writers Workshop — alongside multi-step creative workflows and a shared media library. We're looking forward to seeing what you create!

Current featureset:

- **Video:** Gemini Omni 1.2 Flash (`gemini-omni-1.2-flash`), Veo 3.1, Veo 3.1 Fast, Veo 3.1 Lite
- **Image:** Gemini Nano Banana 3 (default), Gemini Nano Banana 2.1, Gemini 3.1 Flash Image (Nano Banana 2), Gemini 3.1 Flash-Lite Image (Nano Banana 2 Lite), Gemini 3 Pro Image (Nano Banana Pro), plus legacy Imagen 4 (`/imagen`)
- **Music:** Lyria 3 (Pro & Clip), Lyria 2
- **Speech:** Gemini Text-to-Speech (TTS), Chirp 3 HD
- **Text & Ideation:** Gemini Writers Workshop
- **Creative Workflows:** Storyboarder, Character Consistency, Shop the Look, Interior Design, Virtual Try-On, Starter Pack, Motion Portraits, Pixie Compositor
- **Studio Asset Library:** Persistent Firestore & Cloud Storage media browser with provenance inspection
- **Compliance-as-Code (OSCAL):** Validated NIST OSCAL v1.1.3 Component Definition ([`compliance/oscal/component-definition.json`](compliance/oscal/component-definition.json)) mapping Core App and Terraform controls to NIST SP 800-53 Rev 5 and NIST AI RMF, backed by automated security, Checkov, and OSCAL drift CI gates ([Compliance & OSCAL Guide](https://googlecloudplatform.github.io/genmedia-creative-studio/core/compliance/))

Built using [Mesop](https://mesop-dev.github.io/mesop/), an open-source Python UI framework used at Google for rapid AI app development, and the [Studio-style app scaffold](https://github.com/ghchinoy/studio-scaffold).

---

## Web App Quick Start

The core web app requires **Python 3.14+** (installed automatically by [`uv`](https://github.com/astral-sh/uv)) and a Google Cloud project with Vertex AI enabled.

```bash
# 1. Install uv (macOS/Linux) if you don't already have it:
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. Clone the repository:
git clone https://github.com/GoogleCloudPlatform/genmedia-creative-studio.git
cd genmedia-creative-studio

# 3. Authenticate with Application Default Credentials and set your project:
gcloud auth application-default login
cp dotenv.template .env
echo "PROJECT_ID=$(gcloud config get-value project)" >> .env

# 4. Sync dependencies (uv installs Python 3.14 automatically) and start the server:
uv sync
uv run main.py
```

Open <http://localhost:8080/> in Chrome (`/` redirects automatically to `/home`).

---

## Local Development & Smoke Testing

### Cloud Prerequisites for Media Persistence

While the UI boots locally with only `PROJECT_ID` set, saving generated assets and browsing the **Asset Library** use two default Google Cloud resources in your project (configurable via `.env` — see [`dotenv.template`](dotenv.template)):

- **Firestore:** a Standard database named `(default)` (`gcloud firestore databases create --database="(default)" --location=nam5`)
- **Cloud Storage:** a bucket named `${PROJECT_ID}-assets` (`gcloud storage buckets create -l us-central1 gs://${PROJECT_ID}-assets`)

See [Local Setup & Development](https://googlecloudplatform.github.io/genmedia-creative-studio/core/installation/local_setup/), [Environment Variables](https://googlecloudplatform.github.io/genmedia-creative-studio/core/installation/environment_variables/), and the [Developer's Guide](https://googlecloudplatform.github.io/genmedia-creative-studio/core/developers_guide/) for full configuration details.

### Smoke-Test Before You Merge

[`scripts/smoke_test.sh`](scripts/smoke_test.sh) is an automated boot check for the core app: it runs `uv sync`, verifies page/model imports, boots the app under Gunicorn/Uvicorn in `APP_ENV=local` mode on port `8080`, and confirms `GET /` → `/home` (`200`) and `GET /__login` (`200`). Passing `-l` also runs one live Vertex AI `gemini-helium` `generateContent` check on the `global` endpoint when `PROJECT_ID` and ADC are present.

```bash
./scripts/smoke_test.sh        # boot + import + UI check
./scripts/smoke_test.sh -l     # also run the live Vertex generation check
```

Run this before merging any PR that modifies core-app runtime code (`pages/`, `models/`, `state/`, `config/`, `main.py`), alongside `pytest`:

```bash
uv run pytest
```

For end-to-end live generation verification across the Go MCP servers, see [`agent-tools/smoke_generate_and_verify.sh`](agent-tools/smoke_generate_and_verify.sh).

---

## Deploying to Google Cloud

Production deployments of the web studio are provisioned with Terraform and secured behind Identity-Aware Proxy (IAP):

- **Cloud Run (Recommended):** Deploy either behind a Global External Application Load Balancer with a custom domain and managed SSL certificate, or directly using the Cloud Run `.run.app` URL with Cloud Run IAP. After initial Terraform provisioning, build and roll out application updates from the repository root with `./build.sh`. See the **[Cloud Run Deployment Guide](https://googlecloudplatform.github.io/genmedia-creative-studio/core/installation/deploy/)**.
- **Google Kubernetes Engine (Self-Service GKE):** Deploy on GKE Autopilot/Standard with IAP and Workload Identity. See the **[GKE Deployment Guide](https://googlecloudplatform.github.io/genmedia-creative-studio/core/installation/gke/)**.

---

## Documentation Hub

Visit the **[Documentation Hub](https://googlecloudplatform.github.io/genmedia-creative-studio/)** for full guides across both Studio pillars:

- **[GMCS Agent Tools & Plugins](https://googlecloudplatform.github.io/genmedia-creative-studio/experiments/agent-tools/)** & **[MCP Servers & 9 Harnesses](https://googlecloudplatform.github.io/genmedia-creative-studio/experiments/mcp-genmedia/)**
- **[Using the Web Studio](https://googlecloudplatform.github.io/genmedia-creative-studio/core/usage/)** & **[Architecture](https://googlecloudplatform.github.io/genmedia-creative-studio/core/architecture/)**
- **[Responsible AI & Safety](https://googlecloudplatform.github.io/genmedia-creative-studio/core/responsible-ai/)** & **[Compliance & OSCAL](https://googlecloudplatform.github.io/genmedia-creative-studio/core/compliance/)**
- **[FAQ](https://googlecloudplatform.github.io/genmedia-creative-studio/core/faq/)** & **[Changelog & Notices](https://googlecloudplatform.github.io/genmedia-creative-studio/core/changelog/)**

---

## Experiments & Archive

Beyond the two primary Studio pillars, [`experiments/`](experiments/) houses standalone prototypes and multimodal pipelines (Promptlandia, Veo Variations, Run Veo Run, Virtual Try-On, Brand Consistency), while [`archive/`](archive/) retains soft-archived legacy demos. Explore the full catalog in the **[AI Workflows & Experiments Overview](https://googlecloudplatform.github.io/genmedia-creative-studio/experiments/overview/)**.

---

## Contributing

Contributions and bug fixes are welcome! For larger features or architectural changes, please open an issue first to discuss the proposed design. All contributions require signing the Google Contributor License Agreement (CLA).

- Contributor workflow & CLA details: **[CONTRIBUTING.md](CONTRIBUTING.md)**
- Maintainer operations, review discipline, and recurring hygiene: **[docs/repo-management/README.md](docs/repo-management/README.md)**

## Licensing

Code in this repository is licensed under the Apache License, Version 2.0. See **[LICENSE](LICENSE)**.

## Disclaimer

> [!CAUTION]
> This is **not** an officially supported Google product.
> This project is not eligible for the [Google Open Source Software Vulnerability Rewards Program](https://bughunters.google.com/open-source-security).
