#!/usr/bin/env bash
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Hermetic verification suite for the genmedia Agent Plugin:
# - Agent Plugins v1.0.0 manifest & MCP schema conformance
# - Parity across plugin.json, mcp.json, .mcp.json, bin/genmedia-launch, and
#   ../../.claude-plugin/marketplace.json
# - Agent Skills frontmatter conformance & §4.1 containment (no escaping symlinks)

set -euo pipefail

PLUGIN_DIR="$(cd "$(dirname "$0")" && pwd)"
AGENT_TOOLS_DIR="$(cd "${PLUGIN_DIR}/../.." && pwd)"
REPO_ROOT="$(cd "${AGENT_TOOLS_DIR}/.." && pwd)"

sh -n "${PLUGIN_DIR}/bin/genmedia-launch"
if command -v shellcheck >/dev/null 2>&1; then
  shellcheck -S warning "${PLUGIN_DIR}/bin/genmedia-launch"
fi

if [ ! -x "${PLUGIN_DIR}/bin/genmedia-launch" ]; then
  echo "ERROR: bin/genmedia-launch is not executable" >&2
  exit 1
fi

PYTHONDONTWRITEBYTECODE=1 python3 - "$PLUGIN_DIR" "$AGENT_TOOLS_DIR" "$REPO_ROOT" <<'PY'
import json
import os
import re
import sys

plugin_dir, agent_tools_dir, repo_root = sys.argv[1], sys.argv[2], sys.argv[3]

plugin_json = json.load(open(os.path.join(plugin_dir, "plugin.json"), encoding="utf-8"))
mcp_json = json.load(open(os.path.join(plugin_dir, "mcp.json"), encoding="utf-8"))
claude_mcp_json = json.load(open(os.path.join(plugin_dir, ".mcp.json"), encoding="utf-8"))
marketplace = json.load(
    open(os.path.join(agent_tools_dir, ".claude-plugin", "marketplace.json"), encoding="utf-8")
)
root_marketplace = json.load(
    open(os.path.join(repo_root, ".claude-plugin", "marketplace.json"), encoding="utf-8")
)

# 1. Agent Plugins v1.0.0 schema identifiers and closed top-level keys.
assert plugin_json["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
assert plugin_json["name"] == "genmedia"
allowed_plugin_keys = {
    "$schema", "name", "version", "description", "author",
    "homepage", "repository", "license", "keywords", "extensions",
}
unknown_keys = set(plugin_json.keys()) - allowed_plugin_keys
assert not unknown_keys, f"Unknown plugin.json keys: {unknown_keys}"

assert mcp_json["$schema"] == "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"

# 2. Pinned release version consistency across launcher, plugin.json, mcp.json, .mcp.json.
launcher_src = open(os.path.join(plugin_dir, "bin", "genmedia-launch"), encoding="utf-8").read()
m_tag = re.search(r'^PINNED_TAG="(v[^"]+)"', launcher_src, re.M)
assert m_tag, "PINNED_TAG not found in bin/genmedia-launch"
pinned_tag = m_tag.group(1)
assert f"v{plugin_json['version']}" == pinned_tag, (
    f"plugin.json version {plugin_json['version']} != launcher {pinned_tag}"
)
for plat in ("darwin_amd64", "darwin_arm64", "linux_amd64", "linux_arm64", "windows_amd64", "windows_arm64"):
    assert re.search(rf'^PINNED_SHA256_{plat}="[0-9a-f]{{64}}"$', launcher_src, re.M), (
        f"Missing or malformed SHA-256 pin for {plat}"
    )

# 3. All 7 published Official MCP Registry servers wired identically in mcp.json and .mcp.json.
expected_servers = {
    "nanobanana": "mcp-nanobanana-go",
    "gemini-omni": "mcp-omni-go",
    "veo": "mcp-veo-go",
    "lyria": "mcp-lyria-go",
    "gemini": "mcp-gemini-go",
    "gemini-transcribe": "mcp-gemini-transcribe-go",
    "chirp3": "mcp-chirp3-go",
}
assert list(mcp_json["mcpServers"].keys()) == list(expected_servers.keys())
assert list(claude_mcp_json["mcpServers"].keys()) == list(expected_servers.keys())

for srv, binary in expected_servers.items():
    spec_entry = mcp_json["mcpServers"][srv]
    claude_entry = claude_mcp_json["mcpServers"][srv]

    assert spec_entry["type"] == "stdio"
    assert spec_entry["command"] == "./bin/genmedia-launch"
    assert spec_entry["args"] == [binary, "--transport", "stdio"]
    assert spec_entry["env"]["GENMEDIA_RELEASE_TAG"] == pinned_tag
    assert spec_entry["env"]["GENMEDIA_CACHE"] == "${PLUGIN_DATA}/bin"
    assert spec_entry["cwd"] == "${PLUGIN_ROOT}"
    assert "PLUGIN_ROOT" not in spec_entry["env"]
    assert "PLUGIN_DATA" not in spec_entry["env"]

    assert claude_entry["type"] == "stdio"
    assert claude_entry["command"] == "${CLAUDE_PLUGIN_ROOT}/bin/genmedia-launch"
    assert claude_entry["args"] == [binary, "--transport", "stdio"]
    assert claude_entry["env"]["GENMEDIA_RELEASE_TAG"] == pinned_tag

# 4. Skills frontmatter conformance, marketplace alignment, and §4.1 containment.
skills_root = os.path.join(plugin_dir, "skills")
disk_skills = sorted(
    d for d in os.listdir(skills_root) if os.path.isdir(os.path.join(skills_root, d))
)
assert disk_skills, "No skills found in plugin"

plugin_entries = [p for p in marketplace["plugins"] if p["name"] == "genmedia"]
assert len(plugin_entries) == 1
listed_skills = sorted(os.path.basename(p) for p in plugin_entries[0]["skills"])
assert listed_skills == disk_skills, f"marketplace skills {listed_skills} != disk {disk_skills}"

# Root .claude-plugin/marketplace.json must also resolve cleanly from repo root.
root_entries = [p for p in root_marketplace["plugins"] if p["name"] == "genmedia"]
assert len(root_entries) == 1
assert os.path.realpath(os.path.join(repo_root, root_entries[0]["source"])) == os.path.realpath(plugin_dir)
root_listed_skills = sorted(os.path.basename(p) for p in root_entries[0]["skills"])
assert root_listed_skills == disk_skills, f"root marketplace skills {root_listed_skills} != disk {disk_skills}"
for root_rel in root_entries[0]["skills"]:
    assert os.path.isfile(os.path.join(repo_root, root_rel, "SKILL.md")), f"Missing root skill {root_rel}"

for rel_path in plugin_entries[0]["skills"]:
    skill_md = os.path.join(agent_tools_dir, rel_path, "SKILL.md")
    assert os.path.isfile(skill_md), f"Missing {skill_md}"
    text = open(skill_md, encoding="utf-8").read()
    assert text.startswith("---"), f"{skill_md} missing YAML frontmatter"
    fm = text.split("---", 2)[1]
    m_name = re.search(r"^name:\s*(.+)$", fm, re.M)
    m_desc = re.search(r"^description:\s*(.+)$", fm, re.M)
    m_lic = re.search(r"^license:\s*(.+)$", fm, re.M)
    assert m_name and m_name.group(1).strip() == os.path.basename(rel_path)
    assert m_desc and 1 <= len(m_desc.group(1).strip()) <= 1024
    assert m_lic and m_lic.group(1).strip() == "Apache-2.0"

real_plugin_root = os.path.realpath(plugin_dir)
for root, dirs, files in os.walk(plugin_dir):
    for name in dirs + files:
        p = os.path.join(root, name)
        if os.path.islink(p):
            target = os.path.realpath(p)
            assert target == real_plugin_root or target.startswith(real_plugin_root + os.sep), (
                f"Symlink escapes plugin root: {p} -> {target}"
            )

print(
    f"All genmedia plugin checks passed ({len(expected_servers)} servers pinned to {pinned_tag}, "
    f"{len(disk_skills)} bundled skills)."
)
PY
