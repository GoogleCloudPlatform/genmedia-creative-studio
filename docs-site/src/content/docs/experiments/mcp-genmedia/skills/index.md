---
title: "GenMedia Agent Skills"
---

This directory contains a set of expert **Agent Skills** following the [Agent Skills Open Standard](https://agentskills.io), designed to give AI agents and coding harnesses (Claude Code, OpenAI Codex, OpenCode, Hermes, Pi, Rovo Dev CLI, Gemini CLI, Antigravity, DeepSeek Harness) deep domain knowledge on how to orchestrate the Google Cloud AI GenMedia MCP tools.

## Available Skills

- **`install-mcp-genmedia`**: Installs the GenMedia MCP servers from pre-compiled release binaries or Official MCP Registry Docker OCI images and generates client configuration across 9 agent harnesses.
- **`build-mcp-genmedia`**: Builds the mcp-genmedia Go MCP servers from source and configures them. Use this to compile missing or broken MCP tools in restricted environments.
- **`genmedia-producer`**: The high-level orchestrator. Use this for storyboarding, podcast creation, and managing complex production pipelines.
- **`genmedia-video-editor`**: Specialized in post-production. Use this for Gemini Omni & Veo video generation, FFmpeg composition, image-on-video overlays, and creating high-quality GIFs.
- **`genmedia-audio-engineer`**: Specialized in sound design. Use this for high-fidelity speech synthesis, Lyria music generation, and multi-track audio mixing.
- **`genmedia-voice-director`**: Expert in casting, directing, and generating expressive text-to-speech with Gemini TTS. Use this for virtual voice actor personas, two-speaker dialogue, and "take 3 on the bounce" variations.
- **`genmedia-image-artist`**: Specialized in visual arts. Use this for Nano Banana 3 image generation, mask editing, transparent cutouts, layered SVGs, upscaling, and iterative refinement.
- **`story-generator`**: Expert in generating full multi-scene multimedia storybooks (image, video, voice, and music) using direct, native MCP tool calls and parallel subagent orchestration, and packaging them into interactive HTML making-of reports.
- **`agent-aware-cli`**: Guide for designing and implementing CLIs (including Go with Cobra/Viper) that are equally ergonomic for human developers and automated coding agents.

## Installation & Usage

### Cross-Harness Install (`npx skills add` — Recommended)

Install skills into any [agentskills.io](https://agentskills.io)-compatible harness without cloning the repository:

```bash
# List all discoverable skills in the repository
npx skills add GoogleCloudPlatform/genmedia-creative-studio --list

# Install specific skills (for example, Producer and Image Artist)
npx skills add GoogleCloudPlatform/genmedia-creative-studio \
  --skill genmedia-producer \
  --skill genmedia-image-artist
```

### Claude Code Agent Plugin (Servers + Skills Together)

For Claude Code, install the bundled **`genmedia` Agent Plugin** (`experiments/agent_tools/plugins/genmedia`) to get all 7 published Official MCP Registry servers plus 6 creative workflow skills in one step:

```bash
claude plugin marketplace add /path/to/genmedia-creative-studio/experiments/agent_tools
claude plugin install genmedia@vaics-agent-tools
```

### For Gemini CLI (Remote)

You can install these skills directly from GitHub without cloning the repository:

```bash
# Install all skills in this directory
gemini skills install https://github.com/GoogleCloudPlatform/genmedia-creative-studio.git --path experiments/mcp-genmedia/skills

# Install a specific skill (e.g., Producer)
gemini skills install https://github.com/GoogleCloudPlatform/genmedia-creative-studio.git --path experiments/mcp-genmedia/skills/genmedia-producer
```

### For Gemini CLI (Local)

If you have already cloned the repository, Gemini CLI can link to these skills from your workspace. Run the following command within your interactive session:

```bash
/skills link ./skills --scope workspace
```

### For Antigravity

Antigravity discovers skills within the `.agents/skills` directory of your workspace. To install these skills, copy them into your project:

```bash
mkdir -p .agents/skills
cp -r /path/to/this/repo/experiments/mcp-genmedia/skills/* .agents/skills/
```

For global installation across all Antigravity projects:

```bash
mkdir -p ~/.gemini/antigravity/skills
cp -r /path/to/this/repo/experiments/mcp-genmedia/skills/* ~/.gemini/antigravity/skills/
```

### For Rovo CLI

If `~/.rovo` exists, the interactive [source installer](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/experiments/mcp-genmedia/mcp-genmedia-go/install.sh)
offers to copy the bundled skills to [Rovo CLI's personal skills directory](https://community.atlassian.com/forums/discussion/3315222/introducing-rovo-cli-beta)
(`~/.rovo/skills`). Existing entries are skipped. The `--all` flag skips this prompt
and leaves Rovo skills unchanged. See the [Rovo CLI harness guide](../agents/rovo-cli/) to configure the MCP servers.

## Creating New Skills

These skills follow the [Agent Skills Open Standard](https://agentskills.io). Each skill is a directory containing a `SKILL.md` file with YAML frontmatter.

To contribute a new skill:
1. Create a new directory named after your skill.
2. Add a `SKILL.md` file following the standard format (`name`, `description` <= 1024 chars, `license: Apache-2.0`).
3. Provide clear, procedural instructions that help an AI agent navigate the specific tools and edge cases of the workflow.
