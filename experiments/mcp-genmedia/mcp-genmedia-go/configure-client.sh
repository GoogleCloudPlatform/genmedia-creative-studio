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

# Multi-harness MCP client configuration and CLI command generator for
# Google Cloud AI GenMedia MCP servers.
#
# Stdout emits strictly machine-parseable output (JSON, TOML, YAML, or shell
# commands) with no ANSI codes so it can be piped cleanly into jq, files, or
# shells. Target config path hints and warnings go to stderr.

set -euo pipefail

PUBLISHED_SERVERS=(
  nanobanana
  gemini-omni
  veo
  lyria
  gemini
  gemini-transcribe
  chirp3
)

ALL_SERVERS_WITH_AVTOOL=(
  nanobanana
  gemini-omni
  veo
  lyria
  gemini
  gemini-transcribe
  chirp3
  avtool
)

usage() {
  cat <<'EOF'
Usage: ./configure-client.sh --client <CLIENT> [OPTIONS]

Generate ready-to-use MCP configuration (JSON, TOML, YAML) or native CLI add
commands for Google Cloud AI GenMedia MCP servers across agent harnesses.

Required:
  --client <NAME>        Target harness:
                           claude (claude-code), codex (openai-codex),
                           opencode, hermes, dsh (deepseek, deepseek-harness),
                           pi (pi-agent), rovo (rovo-cli, rovodev),
                           gemini (gemini-cli), antigravity (agy)

Options:
  --mode <MODE>          Launch mode: binary (default) or docker (GHCR OCI)
  --format <FORMAT>      Output format: config (default) or cli (claude, codex, pi)
  --servers <LIST>       Comma-separated server list, 'all' (7 Official MCP
                         Registry servers, default), or 'all-with-avtool'
                         (binary mode only). Aliases: omni, transcribe.
  --project <ID>         Google Cloud project ID (defaults to
                         $GOOGLE_CLOUD_PROJECT / $PROJECT_ID or placeholder)
  --bucket <URI>         Optional default GCS bucket for GENMEDIA_BUCKET
                         (defaults to $GENMEDIA_BUCKET if set)
  --location <REGION>    Optional LOCATION override (omitted by default so each
                         server uses its recommended region/global endpoint)
  --tag <TAG>            Docker image tag in --mode docker (default: latest)
  --adc-path <PATH>      Host ADC / service account JSON mounted read-only in
                         --mode docker (defaults to $GOOGLE_APPLICATION_CREDENTIALS
                         or $HOME/.config/gcloud/application_default_credentials.json)
  --bin-dir <DIR>        Optional directory prefix for server binaries in
                         --mode binary (default: bare binary name on PATH)
  --list-clients         Print supported clients and config paths, then exit
  --list-servers         Print supported servers and OCI images, then exit
  -h, --help             Show this help message and exit

Examples:
  ./configure-client.sh --client claude --mode docker --project my-gcp-proj
  ./configure-client.sh --client codex --format cli --servers nanobanana,veo,lyria
  ./configure-client.sh --client opencode --bucket gs://my-genmedia-bucket
  ./configure-client.sh --client dsh --mode binary --project my-gcp-proj
  ./configure-client.sh --client rovo --mode docker --tag 3.29.0
EOF
}

list_clients() {
  cat <<'EOF'
claude       JSON (mcpServers) / cli    .mcp.json or ~/.claude.json
codex        TOML (mcp_servers) / cli   ~/.codex/config.toml
opencode     JSON (mcp, local array)    ~/.config/opencode/opencode.json
hermes       YAML (mcp_servers)         ~/.hermes/config.yaml
dsh          YAML (Cordis - insert:)    ~/.dsh/cordis.patch.yml
pi           JSON (mcpServers) / cli    ~/.pi/agent/mcp.json or .pi/mcp.json
rovo         JSON (mcpServers + stdio)  ~/.rovodev/mcp.json (acli rovodev mcp)
gemini       JSON (mcpServers)          ~/.gemini/settings.json
antigravity  JSON (mcpServers)          ~/.gemini/antigravity-cli/mcp_config.json
EOF
}

list_servers() {
  cat <<'EOF'
nanobanana         mcp-nanobanana-go         ghcr.io/googlecloudplatform/genmedia-nanobanana
gemini-omni        mcp-omni-go               ghcr.io/googlecloudplatform/genmedia-gemini-omni
veo                mcp-veo-go                ghcr.io/googlecloudplatform/genmedia-veo
lyria              mcp-lyria-go              ghcr.io/googlecloudplatform/genmedia-lyria
gemini             mcp-gemini-go             ghcr.io/googlecloudplatform/genmedia-gemini
gemini-transcribe  mcp-gemini-transcribe-go  ghcr.io/googlecloudplatform/genmedia-gemini-transcribe
chirp3             mcp-chirp3-go             ghcr.io/googlecloudplatform/genmedia-chirp3
avtool             mcp-avtool-go             (binary mode only; not published to GHCR)
EOF
}

die() {
  printf 'Error: %s\n' "$1" >&2
  exit 1
}

# Escape a string for JSON, TOML basic strings, and YAML double-quoted scalars.
json_escape() {
  local s="$1"
  s="${s//\\/\\\\}"
  s="${s//\"/\\\"}"
  s="${s//$'\t'/\\t}"
  s="${s//$'\r'/\\r}"
  s="${s//$'\n'/\\n}"
  printf '%s' "$s"
}

# POSIX single-quote escaping for copy-pasteable shell commands.
shell_quote() {
  local s="$1"
  s="${s//\'/\'\\\'\'}"
  printf "'%s'" "$s"
}

normalize_client() {
  local raw
  raw="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$raw" in
    claude|claude-code) printf 'claude' ;;
    codex|openai-codex) printf 'codex' ;;
    opencode) printf 'opencode' ;;
    hermes) printf 'hermes' ;;
    dsh|deepseek|deepseek-harness) printf 'dsh' ;;
    pi|pi-agent) printf 'pi' ;;
    rovo|rovo-cli|rovodev) printf 'rovo' ;;
    gemini|gemini-cli) printf 'gemini' ;;
    antigravity|agy) printf 'antigravity' ;;
    *) die "Unknown client '$1'. Run --list-clients to see supported harnesses." ;;
  esac
}

normalize_server() {
  local raw
  raw="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
  case "$raw" in
    nanobanana|mcp-nanobanana-go|genmedia-nanobanana) printf 'nanobanana' ;;
    gemini-omni|omni|mcp-omni-go|genmedia-gemini-omni) printf 'gemini-omni' ;;
    veo|mcp-veo-go|genmedia-veo) printf 'veo' ;;
    lyria|mcp-lyria-go|genmedia-lyria) printf 'lyria' ;;
    gemini|mcp-gemini-go|genmedia-gemini) printf 'gemini' ;;
    gemini-transcribe|transcribe|mcp-gemini-transcribe-go|genmedia-gemini-transcribe) printf 'gemini-transcribe' ;;
    chirp3|chirp3-hd|mcp-chirp3-go|genmedia-chirp3) printf 'chirp3' ;;
    avtool|mcp-avtool-go|genmedia-avtool) printf 'avtool' ;;
    *) die "Unknown server '$1'. Run --list-servers to see supported servers." ;;
  esac
}

server_binary_name() {
  case "$1" in
    nanobanana) printf 'mcp-nanobanana-go' ;;
    gemini-omni) printf 'mcp-omni-go' ;;
    veo) printf 'mcp-veo-go' ;;
    lyria) printf 'mcp-lyria-go' ;;
    gemini) printf 'mcp-gemini-go' ;;
    gemini-transcribe) printf 'mcp-gemini-transcribe-go' ;;
    chirp3) printf 'mcp-chirp3-go' ;;
    avtool) printf 'mcp-avtool-go' ;;
  esac
}

server_oci_image() {
  case "$1" in
    nanobanana) printf 'ghcr.io/googlecloudplatform/genmedia-nanobanana' ;;
    gemini-omni) printf 'ghcr.io/googlecloudplatform/genmedia-gemini-omni' ;;
    veo) printf 'ghcr.io/googlecloudplatform/genmedia-veo' ;;
    lyria) printf 'ghcr.io/googlecloudplatform/genmedia-lyria' ;;
    gemini) printf 'ghcr.io/googlecloudplatform/genmedia-gemini' ;;
    gemini-transcribe) printf 'ghcr.io/googlecloudplatform/genmedia-gemini-transcribe' ;;
    chirp3) printf 'ghcr.io/googlecloudplatform/genmedia-chirp3' ;;
    avtool) printf '' ;;
  esac
}

is_long_running_server() {
  case "$1" in
    veo|gemini-omni) return 0 ;;
    *) return 1 ;;
  esac
}

# shellcheck disable=SC2088 # Intentional literal '~/' display paths for user hints.
client_config_hint() {
  local hint
  case "$1" in
    claude) hint='.mcp.json (project) or ~/.claude.json (global)' ;;
    codex) hint='~/.codex/config.toml (global) or .codex/config.toml (project)' ;;
    opencode) hint='~/.config/opencode/opencode.json (global) or opencode.json (project)' ;;
    hermes) hint='~/.hermes/config.yaml' ;;
    dsh) hint='~/.dsh/cordis.patch.yml (or dsh web --patch <file>)' ;;
    pi) hint='~/.pi/agent/mcp.json (global) or .pi/mcp.json (project)' ;;
    rovo) hint='~/.rovodev/mcp.json (edit via: acli rovodev mcp)' ;;
    gemini) hint='~/.gemini/settings.json (global) or .gemini/settings.json (project)' ;;
    antigravity) hint='~/.gemini/antigravity-cli/mcp_config.json (or MCP Store -> View raw config)' ;;
  esac
  printf '%s' "$hint"
}

# Globals populated by parse_args and build_server_spec.
CLIENT=""
MODE="binary"
FORMAT="config"
SERVERS_RAW="all"
PROJECT=""
BUCKET=""
LOCATION=""
IMAGE_TAG="latest"
ADC_PATH=""
BIN_DIR=""
SELECTED_SERVERS=()

SPEC_CMD=""
SPEC_ARGS=()
SPEC_ENV_KEYS=()
SPEC_ENV_VALS=()

build_server_spec() {
  local srv="$1"
  local bin_name oci_repo
  bin_name="$(server_binary_name "$srv")"
  oci_repo="$(server_oci_image "$srv")"

  SPEC_CMD=""
  SPEC_ARGS=()
  SPEC_ENV_KEYS=()
  SPEC_ENV_VALS=()

  if [[ "$srv" != "avtool" ]]; then
    SPEC_ENV_KEYS+=("GOOGLE_CLOUD_PROJECT")
    SPEC_ENV_VALS+=("$PROJECT")
  fi

  if [[ -n "$BUCKET" ]]; then
    SPEC_ENV_KEYS+=("GENMEDIA_BUCKET")
    SPEC_ENV_VALS+=("$BUCKET")
  fi

  if [[ -n "$LOCATION" && "$srv" != "avtool" ]]; then
    SPEC_ENV_KEYS+=("LOCATION")
    SPEC_ENV_VALS+=("$LOCATION")
  fi

  if is_long_running_server "$srv"; then
    case "$CLIENT" in
      claude|opencode|hermes)
        SPEC_ENV_KEYS+=("MCP_SERVER_REQUEST_TIMEOUT")
        SPEC_ENV_VALS+=("60000")
        ;;
      gemini)
        SPEC_ENV_KEYS+=("MCP_REQUEST_MAX_TOTAL_TIMEOUT")
        SPEC_ENV_VALS+=("240000")
        SPEC_ENV_KEYS+=("MCP_SERVER_REQUEST_TIMEOUT")
        SPEC_ENV_VALS+=("30000")
        ;;
    esac
  fi

  if [[ "$MODE" == "binary" ]]; then
    if [[ -n "$BIN_DIR" ]]; then
      SPEC_CMD="${BIN_DIR%/}/${bin_name}"
    else
      SPEC_CMD="$bin_name"
    fi
  else
    if [[ -z "$oci_repo" ]]; then
      die "Server '$srv' is not published as a GHCR OCI image; use --mode binary or omit '$srv'."
    fi
    SPEC_CMD="docker"
    SPEC_ARGS=("run" "-i" "--rm")
    local i
    for ((i = 0; i < ${#SPEC_ENV_KEYS[@]}; i++)); do
      SPEC_ARGS+=("-e" "${SPEC_ENV_KEYS[$i]}")
    done
    SPEC_ARGS+=(
      "-e" "GOOGLE_APPLICATION_CREDENTIALS=/creds/adc.json"
      "-v" "${ADC_PATH}:/creds/adc.json:ro"
      "${oci_repo}:${IMAGE_TAG}"
    )
  fi
}

emit_json_string_array() {
  local count="$#"
  if [[ "$count" -eq 0 ]]; then
    printf '[]'
    return
  fi
  printf '['
  local first=1 item
  for item in "$@"; do
    if [[ "$first" -eq 0 ]]; then
      printf ', '
    fi
    printf '"%s"' "$(json_escape "$item")"
    first=0
  done
  printf ']'
}

emit_json_mcp_servers() {
  local include_transport="${1:-0}"
  local include_gemini_timeout="${2:-0}"

  printf '{\n'
  if [[ "$include_gemini_timeout" -eq 1 ]]; then
    printf '  "experimental": {\n'
    printf '    "toolExecutionTimeout": 240000\n'
    printf '  },\n'
  fi
  printf '  "mcpServers": {\n'

  local s_idx srv e_idx
  for ((s_idx = 0; s_idx < ${#SELECTED_SERVERS[@]}; s_idx++)); do
    srv="${SELECTED_SERVERS[$s_idx]}"
    build_server_spec "$srv"
    printf '    "genmedia-%s": {\n' "$(json_escape "$srv")"
    printf '      "command": "%s",\n' "$(json_escape "$SPEC_CMD")"
    printf '      "args": '
    if [[ ${#SPEC_ARGS[@]} -gt 0 ]]; then
      emit_json_string_array "${SPEC_ARGS[@]}"
    else
      emit_json_string_array
    fi
    if [[ "$include_transport" -eq 1 || ${#SPEC_ENV_KEYS[@]} -gt 0 ]]; then
      printf ',\n'
    else
      printf '\n'
    fi

    if [[ "$include_transport" -eq 1 ]]; then
      printf '      "transport": "stdio"'
      if [[ ${#SPEC_ENV_KEYS[@]} -gt 0 ]]; then
        printf ',\n'
      else
        printf '\n'
      fi
    fi

    if [[ ${#SPEC_ENV_KEYS[@]} -gt 0 ]]; then
      printf '      "env": {\n'
      for ((e_idx = 0; e_idx < ${#SPEC_ENV_KEYS[@]}; e_idx++)); do
        printf '        "%s": "%s"' "$(json_escape "${SPEC_ENV_KEYS[$e_idx]}")" "$(json_escape "${SPEC_ENV_VALS[$e_idx]}")"
        if ((e_idx + 1 < ${#SPEC_ENV_KEYS[@]})); then
          printf ',\n'
        else
          printf '\n'
        fi
      done
      printf '      }\n'
    fi

    printf '    }'
    if ((s_idx + 1 < ${#SELECTED_SERVERS[@]})); then
      printf ',\n'
    else
      printf '\n'
    fi
  done

  printf '  }\n'
  printf '}\n'
}

emit_opencode_json() {
  printf '{\n'
  printf '  "$schema": "https://opencode.ai/config.json",\n'
  printf '  "mcp": {\n'

  local s_idx srv e_idx
  for ((s_idx = 0; s_idx < ${#SELECTED_SERVERS[@]}; s_idx++)); do
    srv="${SELECTED_SERVERS[$s_idx]}"
    build_server_spec "$srv"
    local cmd_argv=("$SPEC_CMD")
    if [[ ${#SPEC_ARGS[@]} -gt 0 ]]; then
      cmd_argv+=("${SPEC_ARGS[@]}")
    fi
    printf '    "genmedia-%s": {\n' "$(json_escape "$srv")"
    printf '      "type": "local",\n'
    printf '      "command": '
    emit_json_string_array "${cmd_argv[@]}"
    printf ',\n'
    printf '      "enabled": true'
    if [[ ${#SPEC_ENV_KEYS[@]} -gt 0 ]]; then
      printf ',\n'
      printf '      "environment": {\n'
      for ((e_idx = 0; e_idx < ${#SPEC_ENV_KEYS[@]}; e_idx++)); do
        printf '        "%s": "%s"' "$(json_escape "${SPEC_ENV_KEYS[$e_idx]}")" "$(json_escape "${SPEC_ENV_VALS[$e_idx]}")"
        if ((e_idx + 1 < ${#SPEC_ENV_KEYS[@]})); then
          printf ',\n'
        else
          printf '\n'
        fi
      done
      printf '      }\n'
    else
      printf '\n'
    fi
    printf '    }'
    if ((s_idx + 1 < ${#SELECTED_SERVERS[@]})); then
      printf ',\n'
    else
      printf '\n'
    fi
  done

  printf '  }\n'
  printf '}\n'
}

emit_codex_toml() {
  local s_idx srv e_idx
  for ((s_idx = 0; s_idx < ${#SELECTED_SERVERS[@]}; s_idx++)); do
    srv="${SELECTED_SERVERS[$s_idx]}"
    build_server_spec "$srv"
    if ((s_idx > 0)); then
      printf '\n'
    fi
    printf '[mcp_servers."genmedia-%s"]\n' "$(json_escape "$srv")"
    printf 'command = "%s"\n' "$(json_escape "$SPEC_CMD")"
    printf 'args = '
    if [[ ${#SPEC_ARGS[@]} -gt 0 ]]; then
      emit_json_string_array "${SPEC_ARGS[@]}"
    else
      emit_json_string_array
    fi
    printf '\n'
    if is_long_running_server "$srv"; then
      printf 'tool_timeout_sec = 300\n'
    fi
    if [[ ${#SPEC_ENV_KEYS[@]} -gt 0 ]]; then
      printf '\n[mcp_servers."genmedia-%s".env]\n' "$(json_escape "$srv")"
      for ((e_idx = 0; e_idx < ${#SPEC_ENV_KEYS[@]}; e_idx++)); do
        printf '%s = "%s"\n' "${SPEC_ENV_KEYS[$e_idx]}" "$(json_escape "${SPEC_ENV_VALS[$e_idx]}")"
      done
    fi
  done
}

emit_hermes_yaml() {
  printf 'mcp_servers:\n'
  local s_idx srv a_idx e_idx
  for ((s_idx = 0; s_idx < ${#SELECTED_SERVERS[@]}; s_idx++)); do
    srv="${SELECTED_SERVERS[$s_idx]}"
    build_server_spec "$srv"
    printf '  genmedia-%s:\n' "$srv"
    printf '    command: "%s"\n' "$(json_escape "$SPEC_CMD")"
    if [[ ${#SPEC_ARGS[@]} -eq 0 ]]; then
      printf '    args: []\n'
    else
      printf '    args:\n'
      for ((a_idx = 0; a_idx < ${#SPEC_ARGS[@]}; a_idx++)); do
        printf '      - "%s"\n' "$(json_escape "${SPEC_ARGS[$a_idx]}")"
      done
    fi
    if [[ ${#SPEC_ENV_KEYS[@]} -gt 0 ]]; then
      printf '    env:\n'
      for ((e_idx = 0; e_idx < ${#SPEC_ENV_KEYS[@]}; e_idx++)); do
        printf '      %s: "%s"\n' "${SPEC_ENV_KEYS[$e_idx]}" "$(json_escape "${SPEC_ENV_VALS[$e_idx]}")"
      done
    fi
  done
}

emit_dsh_yaml() {
  printf -- '- insert:\n'
  local s_idx srv a_idx e_idx
  for ((s_idx = 0; s_idx < ${#SELECTED_SERVERS[@]}; s_idx++)); do
    srv="${SELECTED_SERVERS[$s_idx]}"
    build_server_spec "$srv"
    printf '    - id: genmedia-%s\n' "$srv"
    printf "      name: '@deepseek-ai/dsh-mcp-client'\n"
    printf '      config:\n'
    printf '        serverName: genmedia-%s\n' "$srv"
    printf '        transport: stdio\n'
    printf '        command: "%s"\n' "$(json_escape "$SPEC_CMD")"
    if [[ ${#SPEC_ARGS[@]} -eq 0 ]]; then
      printf '        args: []\n'
    else
      printf '        args:\n'
      for ((a_idx = 0; a_idx < ${#SPEC_ARGS[@]}; a_idx++)); do
        printf '          - "%s"\n' "$(json_escape "${SPEC_ARGS[$a_idx]}")"
      done
    fi
    printf '        cwd: !!js process.cwd()\n'
    if is_long_running_server "$srv"; then
      printf '        toolCallTimeoutMs: 300000\n'
    fi
    if [[ ${#SPEC_ENV_KEYS[@]} -gt 0 ]]; then
      printf '        env:\n'
      for ((e_idx = 0; e_idx < ${#SPEC_ENV_KEYS[@]}; e_idx++)); do
        printf '          %s: "%s"\n' "${SPEC_ENV_KEYS[$e_idx]}" "$(json_escape "${SPEC_ENV_VALS[$e_idx]}")"
      done
    fi
  done
}

emit_cli_commands() {
  local s_idx srv e_idx a_idx
  for ((s_idx = 0; s_idx < ${#SELECTED_SERVERS[@]}; s_idx++)); do
    srv="${SELECTED_SERVERS[$s_idx]}"
    build_server_spec "$srv"
    case "$CLIENT" in
      claude)
        # --env is variadic in `claude mcp add`, so the server name must come first.
        printf 'claude mcp add %s' "$(shell_quote "genmedia-${srv}")"
        for ((e_idx = 0; e_idx < ${#SPEC_ENV_KEYS[@]}; e_idx++)); do
          printf ' --env %s' "$(shell_quote "${SPEC_ENV_KEYS[$e_idx]}=${SPEC_ENV_VALS[$e_idx]}")"
        done
        printf ' -- %s' "$(shell_quote "$SPEC_CMD")"
        for ((a_idx = 0; a_idx < ${#SPEC_ARGS[@]}; a_idx++)); do
          printf ' %s' "$(shell_quote "${SPEC_ARGS[$a_idx]}")"
        done
        printf '\n'
        ;;
      codex)
        printf 'codex mcp add %s' "$(shell_quote "genmedia-${srv}")"
        for ((e_idx = 0; e_idx < ${#SPEC_ENV_KEYS[@]}; e_idx++)); do
          printf ' --env %s' "$(shell_quote "${SPEC_ENV_KEYS[$e_idx]}=${SPEC_ENV_VALS[$e_idx]}")"
        done
        printf ' -- %s' "$(shell_quote "$SPEC_CMD")"
        for ((a_idx = 0; a_idx < ${#SPEC_ARGS[@]}; a_idx++)); do
          printf ' %s' "$(shell_quote "${SPEC_ARGS[$a_idx]}")"
        done
        printf '\n'
        ;;
      pi)
        printf 'pi mcp add %s -- %s' "$(shell_quote "genmedia-${srv}")" "$(shell_quote "$SPEC_CMD")"
        for ((a_idx = 0; a_idx < ${#SPEC_ARGS[@]}; a_idx++)); do
          printf ' %s' "$(shell_quote "${SPEC_ARGS[$a_idx]}")"
        done
        printf '\n'
        ;;
      *)
        die "--format cli is supported for claude, codex, and pi (client '$CLIENT' uses --format config; target: $(client_config_hint "$CLIENT"))."
        ;;
    esac
  done
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --client)
        [[ $# -ge 2 ]] || die "--client requires a value."
        CLIENT="$(normalize_client "$2")"
        shift 2
        ;;
      --mode)
        [[ $# -ge 2 ]] || die "--mode requires a value (binary or docker)."
        case "$2" in
          binary|docker) MODE="$2" ;;
          *) die "Unsupported --mode '$2' (expected 'binary' or 'docker')." ;;
        esac
        shift 2
        ;;
      --format)
        [[ $# -ge 2 ]] || die "--format requires a value (config or cli)."
        case "$2" in
          config|cli) FORMAT="$2" ;;
          *) die "Unsupported --format '$2' (expected 'config' or 'cli')." ;;
        esac
        shift 2
        ;;
      --servers)
        [[ $# -ge 2 ]] || die "--servers requires a value."
        SERVERS_RAW="$2"
        shift 2
        ;;
      --project)
        [[ $# -ge 2 ]] || die "--project requires a value."
        PROJECT="$2"
        shift 2
        ;;
      --bucket)
        [[ $# -ge 2 ]] || die "--bucket requires a value."
        BUCKET="$2"
        shift 2
        ;;
      --location)
        [[ $# -ge 2 ]] || die "--location requires a value."
        LOCATION="$2"
        shift 2
        ;;
      --tag)
        [[ $# -ge 2 ]] || die "--tag requires a value."
        IMAGE_TAG="$2"
        shift 2
        ;;
      --adc-path)
        [[ $# -ge 2 ]] || die "--adc-path requires a value."
        ADC_PATH="$2"
        shift 2
        ;;
      --bin-dir)
        [[ $# -ge 2 ]] || die "--bin-dir requires a value."
        BIN_DIR="$2"
        shift 2
        ;;
      --list-clients)
        list_clients
        exit 0
        ;;
      --list-servers)
        list_servers
        exit 0
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        die "Unknown option '$1'. Run with --help for usage."
        ;;
    esac
  done

  [[ -n "$CLIENT" ]] || die "--client is required. Run with --list-clients or --help."

  local used_placeholder_project=0
  if [[ -z "$PROJECT" ]]; then
    if [[ -n "${GOOGLE_CLOUD_PROJECT:-}" ]]; then
      PROJECT="$GOOGLE_CLOUD_PROJECT"
    elif [[ -n "${PROJECT_ID:-}" ]]; then
      PROJECT="$PROJECT_ID"
    else
      PROJECT="YOUR_GOOGLE_CLOUD_PROJECT_ID"
      used_placeholder_project=1
    fi
  fi

  if [[ -z "$BUCKET" && -n "${GENMEDIA_BUCKET:-}" ]]; then
    BUCKET="$GENMEDIA_BUCKET"
  fi
  if [[ -n "$BUCKET" && "$BUCKET" != gs://* ]]; then
    BUCKET="gs://${BUCKET}"
  fi

  if [[ -z "$ADC_PATH" ]]; then
    if [[ -n "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]]; then
      ADC_PATH="$GOOGLE_APPLICATION_CREDENTIALS"
    else
      ADC_PATH="${HOME}/.config/gcloud/application_default_credentials.json"
    fi
  fi

  # Resolve server list with deduplication preserving input order.
  local raw_items=()
  case "$SERVERS_RAW" in
    all|published)
      raw_items=("${PUBLISHED_SERVERS[@]}")
      ;;
    all-with-avtool)
      raw_items=("${ALL_SERVERS_WITH_AVTOOL[@]}")
      ;;
    *)
      local IFS=','
      read -r -a raw_items <<< "$SERVERS_RAW"
      ;;
  esac

  local item norm existing dup
  for item in "${raw_items[@]}"; do
    item="${item#"${item%%[![:space:]]*}"}"
    item="${item%"${item##*[![:space:]]}"}"
    [[ -n "$item" ]] || continue
    norm="$(normalize_server "$item")"
    dup=0
    for existing in "${SELECTED_SERVERS[@]+"${SELECTED_SERVERS[@]}"}"; do
      if [[ "$existing" == "$norm" ]]; then
        dup=1
        break
      fi
    done
    if [[ "$dup" -eq 0 ]]; then
      SELECTED_SERVERS+=("$norm")
    fi
  done

  [[ ${#SELECTED_SERVERS[@]} -gt 0 ]] || die "No servers selected."

  if [[ "$MODE" == "docker" ]]; then
    for item in "${SELECTED_SERVERS[@]}"; do
      if [[ -z "$(server_oci_image "$item")" ]]; then
        die "Server '$item' is not published as a GHCR OCI image; use --mode binary or omit '$item'."
      fi
    done
  fi

  # Helpful target notes on stderr only so stdout stays machine-parseable.
  if [[ "$FORMAT" == "config" ]]; then
    printf '# Target config for %s (%s mode): %s\n' "$CLIENT" "$MODE" "$(client_config_hint "$CLIENT")" >&2
  else
    printf '# Copy-pasteable %s CLI commands (%s mode)\n' "$CLIENT" "$MODE" >&2
    if [[ "$CLIENT" == "pi" ]]; then
      printf '# Note: pi mcp add does not take --env flags; export GOOGLE_CLOUD_PROJECT (and GENMEDIA_BUCKET) in your shell or use --format config.\n' >&2
    fi
  fi
  if [[ "$used_placeholder_project" -eq 1 ]]; then
    printf '# Tip: pass --project <GCP_PROJECT_ID> (or export GOOGLE_CLOUD_PROJECT) to fill in your project ID.\n' >&2
  fi
}

main() {
  parse_args "$@"

  if [[ "$FORMAT" == "cli" ]]; then
    emit_cli_commands
    return
  fi

  case "$CLIENT" in
    claude|antigravity|pi)
      emit_json_mcp_servers 0 0
      ;;
    rovo)
      emit_json_mcp_servers 1 0
      ;;
    gemini)
      emit_json_mcp_servers 0 1
      ;;
    opencode)
      emit_opencode_json
      ;;
    codex)
      emit_codex_toml
      ;;
    hermes)
      emit_hermes_yaml
      ;;
    dsh)
      emit_dsh_yaml
      ;;
  esac
}

main "$@"
