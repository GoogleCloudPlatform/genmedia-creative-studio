#!/bin/bash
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

# Hermetic verification suite for configure-client.sh across all 9 supported
# agent harnesses, binary and docker modes, CLI output, escaping, and error paths.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
GEN="${SCRIPT_DIR}/configure-client.sh"

# Ensure ambient user env vars never leak into assertions.
unset GOOGLE_CLOUD_PROJECT PROJECT_ID GENMEDIA_BUCKET GOOGLE_APPLICATION_CREDENTIALS

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

# 1. JSON harnesses (binary and docker modes) produce valid JSON with expected keys.
for client in claude antigravity pi rovo gemini opencode; do
  for mode in binary docker; do
    out="${TMP_DIR}/${client}_${mode}.json"
    bash "$GEN" \
      --client "$client" \
      --mode "$mode" \
      --project "demo-proj" \
      --bucket "demo-bucket" \
      --tag "3.29.0" \
      --adc-path "/tmp/my creds/adc.json" \
      > "$out" 2>/dev/null

    python3 - "$client" "$mode" "$out" <<'PY'
import json, sys

client, mode, path = sys.argv[1], sys.argv[2], sys.argv[3]
data = json.load(open(path, encoding="utf-8"))

expected_servers = [
    "genmedia-nanobanana",
    "genmedia-gemini-omni",
    "genmedia-veo",
    "genmedia-lyria",
    "genmedia-gemini",
    "genmedia-gemini-transcribe",
    "genmedia-chirp3",
]

if client == "opencode":
    assert data["$schema"] == "https://opencode.ai/config.json"
    servers = data["mcp"]
    assert list(servers.keys()) == expected_servers
    for name, cfg in servers.items():
        assert cfg["type"] == "local"
        assert cfg["enabled"] is True
        assert cfg["environment"]["GOOGLE_CLOUD_PROJECT"] == "demo-proj"
        assert cfg["environment"]["GENMEDIA_BUCKET"] == "gs://demo-bucket"
        if mode == "docker":
            assert cfg["command"][0] == "docker"
            assert "/tmp/my creds/adc.json:/creds/adc.json:ro" in cfg["command"]
            assert any(a.endswith(":3.29.0") for a in cfg["command"])
        else:
            assert len(cfg["command"]) == 1 and cfg["command"][0].startswith("mcp-")
else:
    if client == "gemini":
        assert data["experimental"]["toolExecutionTimeout"] == 240000
    servers = data["mcpServers"]
    assert list(servers.keys()) == expected_servers
    for name, cfg in servers.items():
        assert cfg["env"]["GOOGLE_CLOUD_PROJECT"] == "demo-proj"
        assert cfg["env"]["GENMEDIA_BUCKET"] == "gs://demo-bucket"
        if client == "rovo":
            assert cfg["transport"] == "stdio"
        if mode == "docker":
            assert cfg["command"] == "docker"
            assert "/tmp/my creds/adc.json:/creds/adc.json:ro" in cfg["args"]
            assert any(a.endswith(":3.29.0") for a in cfg["args"])
        else:
            assert cfg["command"].startswith("mcp-")
            assert cfg["args"] == []
    if client == "gemini":
        assert servers["genmedia-veo"]["env"]["MCP_REQUEST_MAX_TOTAL_TIMEOUT"] == "240000"
        assert servers["genmedia-gemini-omni"]["env"]["MCP_REQUEST_MAX_TOTAL_TIMEOUT"] == "240000"
PY
  done
done

# 2. Codex TOML parses cleanly with Python 3.11+ tomllib (binary & docker).
for mode in binary docker; do
  out="${TMP_DIR}/codex_${mode}.toml"
  bash "$GEN" \
    --client codex \
    --mode "$mode" \
    --project "demo-proj" \
    --bucket "gs://demo-bucket" \
    --servers "nanobanana,veo,omni" \
    > "$out" 2>/dev/null

  python3 - "$mode" "$out" <<'PY'
import sys

try:
    import tomllib
except ModuleNotFoundError:
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        print("Skipping TOML parse check: neither tomllib nor tomli is available.", file=sys.stderr)
        sys.exit(0)

mode, path = sys.argv[1], sys.argv[2]
data = tomllib.load(open(path, "rb"))
servers = data["mcp_servers"]
assert list(servers.keys()) == ["genmedia-nanobanana", "genmedia-veo", "genmedia-gemini-omni"]
assert servers["genmedia-veo"]["tool_timeout_sec"] == 300
assert servers["genmedia-gemini-omni"]["tool_timeout_sec"] == 300
assert "tool_timeout_sec" not in servers["genmedia-nanobanana"]
if mode == "docker":
    assert servers["genmedia-nanobanana"]["command"] == "docker"
    assert "ghcr.io/googlecloudplatform/genmedia-nanobanana:latest" in servers["genmedia-nanobanana"]["args"]
else:
    assert servers["genmedia-nanobanana"]["command"] == "mcp-nanobanana-go"
PY
done

# 3. Hermes and DeepSeek Harness (dsh) YAML structures.
hermes_out="${TMP_DIR}/hermes.yml"
bash "$GEN" --client hermes --mode binary --project "demo-proj" --servers "veo,lyria" > "$hermes_out" 2>/dev/null
grep -q '^mcp_servers:$' "$hermes_out"
grep -q '^  genmedia-veo:$' "$hermes_out"
grep -q '^    command: "mcp-veo-go"$' "$hermes_out"
grep -q '^      MCP_SERVER_REQUEST_TIMEOUT: "60000"$' "$hermes_out"

dsh_out="${TMP_DIR}/dsh.yml"
bash "$GEN" --client dsh --mode docker --project "demo-proj" --servers "veo,nanobanana" > "$dsh_out" 2>/dev/null
grep -q '^- insert:$' "$dsh_out"
grep -q "name: '@deepseek-ai/dsh-mcp-client'" "$dsh_out"
grep -q 'cwd: !!js process.cwd()' "$dsh_out"
grep -q 'toolCallTimeoutMs: 300000' "$dsh_out"
grep -q 'ghcr.io/googlecloudplatform/genmedia-veo:latest' "$dsh_out"

# 4. Native CLI command output (--format cli).
claude_cli="${TMP_DIR}/claude.sh"
bash "$GEN" --client claude --format cli --mode binary --bin-dir "/opt/genmedia bin" --project "demo-proj" --servers "nanobanana,avtool" > "$claude_cli" 2>/dev/null
claude_docker_cli="${TMP_DIR}/claude_docker.sh"
bash "$GEN" --client claude --format cli --mode docker --project "demo-proj" --bucket "gs://demo-bucket" --servers "nanobanana" > "$claude_docker_cli" 2>/dev/null
# `claude mcp add --env` is variadic: a server name placed after it is parsed as another KEY=value.
if grep -hv "^claude mcp add 'genmedia-" "$claude_cli" "$claude_docker_cli" >&2; then
  echo "Expected the server name before --env in 'claude mcp add' commands" >&2
  exit 1
fi
grep -q "claude mcp add 'genmedia-nanobanana' --env 'GOOGLE_CLOUD_PROJECT=demo-proj' -- '/opt/genmedia bin/mcp-nanobanana-go'" "$claude_cli"
grep -q "claude mcp add 'genmedia-avtool' -- '/opt/genmedia bin/mcp-avtool-go'" "$claude_cli"
grep -q "claude mcp add 'genmedia-nanobanana' --env 'GOOGLE_CLOUD_PROJECT=demo-proj' --env 'GENMEDIA_BUCKET=gs://demo-bucket' -- 'docker' 'run' '-i' '--rm'" "$claude_docker_cli"

codex_cli="${TMP_DIR}/codex.sh"
bash "$GEN" --client codex --format cli --mode docker --project "demo-proj" --servers "lyria" > "$codex_cli" 2>/dev/null
grep -q "codex mcp add 'genmedia-lyria' --env 'GOOGLE_CLOUD_PROJECT=demo-proj' -- 'docker' 'run' '-i' '--rm'" "$codex_cli"

pi_cli="${TMP_DIR}/pi.sh"
bash "$GEN" --client pi --format cli --mode binary --project "demo-proj" --servers "chirp3" > "$pi_cli" 2>/dev/null
grep -q "pi mcp add 'genmedia-chirp3' -- 'mcp-chirp3-go'" "$pi_cli"

# 5. Error paths: avtool rejected in docker mode with zero stdout; unsupported --format cli; unknown client.
for bad_servers in "avtool" "nanobanana,avtool" "all-with-avtool"; do
  err_stdout="${TMP_DIR}/err_${bad_servers//,/_}.out"
  if bash "$GEN" --client claude --mode docker --servers "$bad_servers" > "$err_stdout" 2>/dev/null; then
    echo "Expected --mode docker --servers '${bad_servers}' to fail" >&2
    exit 1
  fi
  if [[ -s "$err_stdout" ]]; then
    echo "Expected empty stdout when --mode docker --servers '${bad_servers}' fails" >&2
    exit 1
  fi
done
if bash "$GEN" --client opencode --format cli --servers "nanobanana" >/dev/null 2>&1; then
  echo "Expected opencode --format cli to fail" >&2
  exit 1
fi
if bash "$GEN" --client nonexistent >/dev/null 2>&1; then
  echo "Expected unknown client to fail" >&2
  exit 1
fi

# 6. Client aliases, genmedia-avtool alias, and deduplication work cleanly.
alias_out="${TMP_DIR}/alias.json"
bash "$GEN" --client agy --servers "omni,gemini-omni,transcribe,genmedia-avtool" --project "demo-proj" > "$alias_out" 2>/dev/null
python3 - "$alias_out" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
assert list(data["mcpServers"].keys()) == [
    "genmedia-gemini-omni",
    "genmedia-gemini-transcribe",
    "genmedia-avtool",
]
assert data["mcpServers"]["genmedia-avtool"]["command"] == "mcp-avtool-go"
PY

echo "All configure-client.sh checks passed."
