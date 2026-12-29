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

set -euo pipefail

# GenMedia MCP Servers Online Installation Script
# Downloads and installs pre-compiled binaries for your OS and architecture,
# and optionally installs bundled Agent Skills for detected agentskills.io
# clients or explicit --skills-dir targets.
#
# Usage:
#   curl -sL https://raw.githubusercontent.com/GoogleCloudPlatform/genmedia-creative-studio/main/experiments/mcp-genmedia/mcp-genmedia-go/install-online.sh | bash
#   curl -sL https://raw.githubusercontent.com/GoogleCloudPlatform/genmedia-creative-studio/main/experiments/mcp-genmedia/mcp-genmedia-go/install-online.sh | bash -s -- --non-interactive --skills-dir ~/.claude/skills

REPO="GoogleCloudPlatform/genmedia-creative-studio"
INSTALL_DIR="$HOME/.local/bin"
ARCHIVE_PREFIX="genmedia-mcp-servers"
NON_INTERACTIVE=0
EXPLICIT_SKILLS_DIRS=()
PROMPT_REPLY=""

echo_info() { printf "\033[1;34m==>\033[0m %s\n" "$1"; }
echo_success() { printf "\033[1;32m==>\033[0m %s\n" "$1"; }
echo_warn() { printf "\033[1;33m==>\033[0m %s\n" "$1"; }
echo_err() { printf "\033[1;31mError:\033[0m %s\n" "$1" >&2; }

usage() {
    cat <<'EOF'
Usage: install-online.sh [OPTIONS]

Download and install pre-compiled Google Cloud AI GenMedia MCP server binaries
from GitHub Releases, plus optional Agent Skills for detected clients.

Options:
  --non-interactive       Skip all interactive prompts (skills, extensions, APIs).
  --skills-dir <PATH>     Install bundled Agent Skills directly into <PATH>
                          (may be specified multiple times; works with --non-interactive).
  --install-dir <PATH>    Directory for installed binaries (default: ~/.local/bin).
  -h, --help              Show this help message and exit.
EOF
}

# Safe prompt reader: when streamed via `curl ... | bash` (BASH_SOURCE[0] is
# empty), stdin carries the script itself, so read interactive replies from
# /dev/tty if readable (otherwise default to empty/No without hanging).
read_prompt_reply() {
    local prompt="$1"
    PROMPT_REPLY=""
    if [[ "$NON_INTERACTIVE" -eq 1 ]]; then
        return 0
    fi
    if [[ -z "${BASH_SOURCE[0]:-}" ]]; then
        if [[ -r /dev/tty ]]; then
            read -r -p "$prompt" PROMPT_REPLY < /dev/tty || PROMPT_REPLY=""
        fi
    else
        read -r -p "$prompt" PROMPT_REPLY || PROMPT_REPLY=""
    fi
}

# Declarative table of agentskills.io-compatible clients:
#   "Display Name|Detect Directory|Target Skills Directory"
# Kept strictly in sync with install.sh.
skill_client_specs() {
    printf '%s\n' \
        "Gemini CLI|${HOME}/.gemini|${HOME}/.gemini/skills" \
        "Antigravity|${HOME}/.gemini/antigravity|${HOME}/.gemini/antigravity/skills" \
        "Claude Code|${HOME}/.claude|${HOME}/.claude/skills" \
        "OpenAI Codex|${HOME}/.codex|${HOME}/.codex/skills" \
        "Opencode|${HOME}/.config/opencode|${HOME}/.config/opencode/skills" \
        "Hermes|${HOME}/.hermes|${HOME}/.hermes/skills" \
        "Pi Agent|${HOME}/.pi|${HOME}/.pi/agent/skills" \
        "DeepSeek Harness (dsh)|${HOME}/.dsh|${HOME}/.dsh/skills" \
        "Rovo CLI|${HOME}/.rovo|${HOME}/.rovo/skills" \
        "Rovo Dev CLI|${HOME}/.rovodev|${HOME}/.rovodev/skills" \
        "Shared Agent Skills (~/.agents)|${HOME}/.agents|${HOME}/.agents/skills"
}

# Hardened copy helper for Agent Skills.
# Copies only directories containing SKILL.md, skips existing entries (including
# dangling symlinks), and cleans up partial target directories if cp -R fails.
install_skills_to_dir() {
    local src_dir="$1" dest="$2" skill target
    mkdir -p "$dest" || return 1
    for skill in "$src_dir"/*; do
        [[ -d "$skill" && -f "$skill/SKILL.md" ]] || continue
        target="$dest/${skill##*/}"
        if [[ -e "$target" || -L "$target" ]]; then
            echo_warn "Skipping existing $target"
            continue
        fi
        if ! mkdir "$target"; then
            echo_err "Could not create $target"
            return 1
        fi
        if ! cp -R "$skill/." "$target"; then
            rm -rf "$target"
            return 1
        fi
        echo_success "Installed $target"
    done
}

# Install bundled Agent Skills from an extracted archive directory across
# explicit --skills-dir targets and detected clients (no duplicate prompts).
setup_agent_skills_from_dir() {
    local tmp_dir="$1"
    local skills_src=""

    if [[ -d "${tmp_dir}/skills" ]]; then
        skills_src="${tmp_dir}/skills"
    elif [[ -d "${tmp_dir}/gemini-extensions/antigravity/.agents/skills" ]]; then
        skills_src="${tmp_dir}/gemini-extensions/antigravity/.agents/skills"
    fi

    if [[ -z "$skills_src" ]]; then
        if [[ "${#EXPLICIT_SKILLS_DIRS[@]}" -gt 0 ]]; then
            echo_warn "No bundled skills found in release archive; install full skills via: npx skills add GoogleCloudPlatform/genmedia-creative-studio"
        fi
        return 0
    fi

    echo ""
    echo_info "Found bundled Agent Skills in release archive."

    # Explicit --skills-dir targets always install without prompting.
    local custom_dest
    for custom_dest in "${EXPLICIT_SKILLS_DIRS[@]+"${EXPLICIT_SKILLS_DIRS[@]}"}"; do
        echo_info "Installing Agent Skills to ${custom_dest}..."
        install_skills_to_dir "$skills_src" "$custom_dest" || return 1
    done

    if [[ "$NON_INTERACTIVE" -eq 1 ]]; then
        return 0
    fi

    local clients=()
    local line
    while IFS= read -r line; do
        clients+=("$line")
    done < <(skill_client_specs)

    local entry client_name detect_dir dest_dir
    for entry in "${clients[@]}"; do
        IFS='|' read -r client_name detect_dir dest_dir <<< "$entry"
        if [[ -d "$detect_dir" ]]; then
            read_prompt_reply "Install these skills for ${client_name} in ${dest_dir}? (y/N): "
            case "$PROMPT_REPLY" in
                [yY]|[yY][eE][sS])
                    install_skills_to_dir "$skills_src" "$dest_dir" || return 1
                    ;;
            esac
        fi
    done
}

parse_args() {
    INSTALL_DIR="$HOME/.local/bin"
    NON_INTERACTIVE=0
    EXPLICIT_SKILLS_DIRS=()

    while [[ $# -gt 0 ]]; do
        case "$1" in
            --non-interactive)
                NON_INTERACTIVE=1
                shift
                ;;
            --skills-dir)
                if [[ $# -lt 2 || -z "$2" ]]; then
                    echo_err "--skills-dir requires a non-empty path."
                    exit 1
                fi
                EXPLICIT_SKILLS_DIRS+=("$2")
                shift 2
                ;;
            --skills-dir=*)
                local dir_val="${1#*=}"
                if [[ -z "$dir_val" ]]; then
                    echo_err "--skills-dir requires a non-empty path."
                    exit 1
                fi
                EXPLICIT_SKILLS_DIRS+=("$dir_val")
                shift
                ;;
            --install-dir)
                if [[ $# -lt 2 || -z "$2" ]]; then
                    echo_err "--install-dir requires a non-empty path."
                    exit 1
                fi
                INSTALL_DIR="$2"
                shift 2
                ;;
            --install-dir=*)
                local inst_val="${1#*=}"
                if [[ -z "$inst_val" ]]; then
                    echo_err "--install-dir requires a non-empty path."
                    exit 1
                fi
                INSTALL_DIR="$inst_val"
                shift
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                echo_err "Unknown option: $1"
                usage >&2
                exit 1
                ;;
        esac
    done
}

main() {
    parse_args "$@"

    local os arch
    os="$(uname -s | tr '[:upper:]' '[:lower:]')"
    arch="$(uname -m)"

    case "$arch" in
        x86_64) arch="amd64" ;;
        arm64|aarch64) arch="arm64" ;;
        *) echo_err "Unsupported architecture: $arch"; exit 1 ;;
    esac

    local latest_url="https://api.github.com/repos/${REPO}/releases"
    echo_info "Checking GitHub for the latest MCP release..."

    local release_data
    if command -v curl >/dev/null 2>&1; then
        release_data=$(curl -sL "$latest_url")
    else
        release_data=$(wget -qO- "$latest_url")
    fi

    local tag
    tag=$(printf '%s\n' "$release_data" | grep '"tag_name": "mcp-v' | head -n 1 | awk -F'"' '{print $4}' || true)

    if [[ -z "$tag" ]]; then
        echo_err "Could not find a valid mcp-v* release tag on GitHub."
        echo_err "Make sure an automated release has been published for the MCP servers."
        exit 1
    fi
    echo_info "Found version: ${tag}"

    local tarball="${ARCHIVE_PREFIX}_${os}_${arch}.tar.gz"
    local clean_tag="${tag#mcp-}"
    local download_url="https://github.com/${REPO}/releases/download/v${clean_tag#v}/${tarball}"

    echo_info "Downloading ${tarball}..."
    local tmp_dir
    tmp_dir=$(mktemp -d)
    # shellcheck disable=SC2064
    trap "rm -rf \"$tmp_dir\"" EXIT

    if command -v curl >/dev/null 2>&1; then
        curl -sL -f "$download_url" -o "$tmp_dir/$tarball" || {
            echo_err "Failed to download $download_url. The binaries for your architecture might not be available yet."
            exit 1
        }
    else
        wget -qO "$tmp_dir/$tarball" "$download_url" || {
            echo_err "Failed to download $download_url."
            exit 1
        }
    fi

    echo_info "Extracting binaries..."
    tar -xzf "$tmp_dir/$tarball" -C "$tmp_dir"

    mkdir -p "$INSTALL_DIR"

    # Install bundled Agent Skills (declarative multi-harness table + --skills-dir).
    setup_agent_skills_from_dir "$tmp_dir"

    # Install Gemini Extensions if present in the tarball (interactive only).
    if [[ "$NON_INTERACTIVE" -eq 0 && -d "$tmp_dir/gemini-extensions" ]]; then
        echo ""
        read_prompt_reply "Are you using Gemini CLI? Would you like to install the Google GenMedia extensions for it? (y/N): "
        case "$PROMPT_REPLY" in
            [yY]|[yY][eE][sS])
                echo_info "Installing Gemini CLI Extensions..."
                local gemini_ext_dir="$HOME/.gemini/extensions"
                mkdir -p "$gemini_ext_dir"
                cp -R "$tmp_dir/gemini-extensions/"* "$gemini_ext_dir/"
                echo_success "Extensions installed to $gemini_ext_dir"
                echo_info "Restart Gemini CLI and run '/extensions list' to configure them!"
                ;;
            *)
                echo_info "Skipping Gemini CLI extensions installation."
                ;;
        esac
    fi

    echo_info "Installing binaries to ${INSTALL_DIR}..."
    mv "$tmp_dir"/mcp-*-go "$INSTALL_DIR/" 2>/dev/null || true
    if ls "$INSTALL_DIR"/mcp-*-go 1> /dev/null 2>&1; then
        chmod +x "$INSTALL_DIR"/mcp-*-go
    else
        echo_err "No binaries found in the archive."
        exit 1
    fi

    # macOS Gatekeeper will silently SIGKILL (exit 137) downloaded binaries that
    # aren't signed with a trusted/valid signature, since they inherit a
    # quarantine attribute from being fetched over the network. Our release
    # binaries are unsigned, so clear the quarantine flag and apply an ad-hoc
    # signature to let them run.
    if [[ "$os" == "darwin" ]]; then
        if command -v xattr >/dev/null 2>&1; then
            xattr -dr com.apple.quarantine "$INSTALL_DIR"/mcp-*-go 2>/dev/null || true
        fi
        if command -v codesign >/dev/null 2>&1; then
            echo_info "Ad-hoc signing binaries for macOS Gatekeeper..."
            local bin
            for bin in "$INSTALL_DIR"/mcp-*-go; do
                codesign --force --sign - "$bin" 2>/dev/null || echo_err "Failed to sign $bin; it may be blocked by Gatekeeper. Run: codesign --force --sign - \"$bin\""
            done
        fi
    fi

    echo_success "Installation successful!"
    echo_info "The following servers were installed:"
    local installed_bin
    for installed_bin in "$INSTALL_DIR"/mcp-*-go; do
        printf '  - %s\n' "$(basename "$installed_bin")"
    done

    if [[ ! ":$PATH:" == *":$INSTALL_DIR:"* ]]; then
        echo ""
        echo_warn "WARNING: Your PATH does not include $INSTALL_DIR"
        echo "To run these servers, please add the following to your shell configuration file (~/.bashrc, ~/.zshrc, etc.):"
        echo "  export PATH=\"\$PATH:$INSTALL_DIR\""
    fi

    # Check and optionally enable required Google Cloud APIs
    local required_apis=("aiplatform.googleapis.com" "texttospeech.googleapis.com" "storage.googleapis.com")
    local gcp_project="${GOOGLE_CLOUD_PROJECT:-${PROJECT_ID:-}}"
    if [[ -z "$gcp_project" ]] && command -v gcloud >/dev/null 2>&1; then
        gcp_project=$(gcloud config get-value project 2>/dev/null || true)
    fi

    if [[ -n "$gcp_project" ]] && command -v gcloud >/dev/null 2>&1; then
        echo ""
        echo_info "Checking required Google Cloud APIs in project ${gcp_project}..."
        local enabled_apis
        if enabled_apis=$(gcloud services list --enabled --project="$gcp_project" --format="value(config.name)" 2>/dev/null); then
            local missing_apis=() api
            for api in "${required_apis[@]}"; do
                if ! printf '%s\n' "$enabled_apis" | grep -Fxq "$api"; then
                    missing_apis+=("$api")
                fi
            done
            if [[ "${#missing_apis[@]}" -eq 0 ]]; then
                echo_success "All required Google Cloud APIs are enabled (${required_apis[*]})."
            else
                echo_warn "WARNING: The following required Google Cloud APIs are not enabled in ${gcp_project}:"
                for api in "${missing_apis[@]}"; do
                    echo "  - $api"
                done
                if [[ "$NON_INTERACTIVE" -eq 0 ]]; then
                    read_prompt_reply "Would you like to enable these Google Cloud APIs now? (y/N): "
                    case "$PROMPT_REPLY" in
                        [yY]|[yY][eE][sS])
                            gcloud services enable "${missing_apis[@]}" --project="$gcp_project" && echo_success "Enabled required Google Cloud APIs."
                            ;;
                        *)
                            echo_info "Run manually: gcloud services enable ${missing_apis[*]} --project=${gcp_project}"
                            ;;
                    esac
                else
                    echo_info "Run manually: gcloud services enable ${missing_apis[*]} --project=${gcp_project}"
                fi
            fi
        else
            echo_info "Ensure required Google Cloud APIs are enabled: gcloud services enable ${required_apis[*]} --project=${gcp_project}"
        fi
    else
        echo ""
        echo_info "Ensure required Google Cloud APIs are enabled in your GCP project:"
        echo "  gcloud services enable ${required_apis[*]}"
    fi
}

if [[ "${BASH_SOURCE[0]:-}" == "$0" || -z "${BASH_SOURCE[0]:-}" ]]; then
    main "$@"
fi
