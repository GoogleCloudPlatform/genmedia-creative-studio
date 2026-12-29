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

# Hermetic verification suite for unified Agent Skills installation across both
# install.sh (source installer) and install-online.sh (release binary installer)
# without building Go servers or contacting GitHub / Google Cloud.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_SH="${SCRIPT_DIR}/install.sh"
INSTALL_ONLINE_SH="${SCRIPT_DIR}/install-online.sh"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# ---------------------------------------------------------------------------
# 1. Parity check: declarative skill_client_specs matches across both scripts.
# ---------------------------------------------------------------------------
spec_local="$(HOME="/mock/home" bash -c 'source "$1"; skill_client_specs' _ "$INSTALL_SH")"
spec_online="$(HOME="/mock/home" bash -c 'source "$1"; skill_client_specs' _ "$INSTALL_ONLINE_SH")"
if [[ "$spec_local" != "$spec_online" ]]; then
  echo "Expected identical skill_client_specs in install.sh and install-online.sh" >&2
  exit 1
fi
client_count="$(printf '%s\n' "$spec_local" | wc -l | tr -d ' ')"
if [[ "$client_count" -lt 10 ]]; then
  echo "Expected at least 10 clients in declarative table, got $client_count" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# 2. Source installer (install.sh): detection, opt-out, --all, conflicts,
#    multi-harness table, --skills-dir, and partial cp cleanup.
# ---------------------------------------------------------------------------
export HOME="$tmp/test home" GOOGLE_CLOUD_PROJECT=test-project
export PATH="$HOME/go/bin:/usr/bin:/bin"
dest="$HOME/.rovo/skills"
mkdir -p "$HOME/go/bin" "$tmp/src/mcp-test-go" \
  "$tmp/skills/demo" "$tmp/skills/empty" "$tmp/skills/existing"
printf '#!/bin/sh\nexit 0\n' > "$HOME/go/bin/go"
printf '#!/bin/sh\nexit 1\n' > "$HOME/go/bin/gcloud"
chmod +x "$HOME/go/bin/go" "$HOME/go/bin/gcloud"
echo demo > "$tmp/skills/demo/SKILL.md"
echo existing > "$tmp/skills/existing/SKILL.md"
echo readme > "$tmp/skills/README.md"
cp "$INSTALL_SH" "$tmp/src/"
cd "$tmp/src"

# Only offer personal skills if a client config directory already exists.
printf '1\ny\n' | bash install.sh
test ! -e "$HOME/.rovo"

# Rovo CLI opt-out and --all non-interactive behavior.
mkdir "$HOME/.rovo"
printf '1\nn\n' | bash install.sh
test ! -e "$dest"
printf 'y\n' | bash install.sh --all
test ! -e "$dest"

# --all honors non-interactive across ALL detected clients (e.g., Gemini, Claude, Rovo).
mkdir -p "$HOME/.gemini" "$HOME/.claude"
printf 'y\ny\ny\n' | bash install.sh --all
test ! -e "$HOME/.gemini/skills"
test ! -e "$HOME/.claude/skills"
test ! -e "$HOME/.rovo/skills"
rmdir "$HOME/.gemini" "$HOME/.claude"

# Existing entries and dangling symlinks are preserved; non-skill dirs & files skipped.
mkdir -p "$dest/existing"
echo custom > "$dest/existing/SKILL.md"
ln -s missing "$dest/demo"
printf '1\ny\n' | bash install.sh
test -L "$dest/demo"
unlink "$dest/demo"
printf '0\ny\n' | bash install.sh
cmp ../skills/demo/SKILL.md "$dest/demo/SKILL.md"
grep -qx custom "$dest/existing/SKILL.md"
test ! -e "$dest/empty"
test ! -e "$dest/README.md"

# Multi-harness table covers Claude Code, Codex, Opencode, Hermes, Pi, dsh,
# Rovo Dev CLI, Antigravity, Gemini CLI, and shared ~/.agents/skills.
multi_home="$tmp/multi home"
mkdir -p \
  "$multi_home/.gemini/antigravity" \
  "$multi_home/.claude" \
  "$multi_home/.codex" \
  "$multi_home/.config/opencode" \
  "$multi_home/.hermes" \
  "$multi_home/.pi" \
  "$multi_home/.dsh" \
  "$multi_home/.rovodev" \
  "$multi_home/.agents"
HOME="$multi_home" \
  bash -c '
    set -euo pipefail
    source ./install.sh
    # 10 detected clients (all except ~/.rovo): answer y to each.
    printf "y\ny\ny\ny\ny\ny\ny\ny\ny\ny\n" | setup_agent_skills 0
  '
for target_dir in \
  "$multi_home/.gemini/skills" \
  "$multi_home/.gemini/antigravity/skills" \
  "$multi_home/.claude/skills" \
  "$multi_home/.codex/skills" \
  "$multi_home/.config/opencode/skills" \
  "$multi_home/.hermes/skills" \
  "$multi_home/.pi/agent/skills" \
  "$multi_home/.dsh/skills" \
  "$multi_home/.rovodev/skills" \
  "$multi_home/.agents/skills"; do
  cmp ../skills/demo/SKILL.md "$target_dir/demo/SKILL.md"
done

# Generic --skills-dir flag (including spaces and --all non-interactive mode).
custom_a="$tmp/custom skills a"
custom_b="$tmp/custom skills b"
bash install.sh --all --skills-dir "$custom_a" --skills-dir="$custom_b"
cmp ../skills/demo/SKILL.md "$custom_a/demo/SKILL.md"
cmp ../skills/demo/SKILL.md "$custom_b/demo/SKILL.md"
test ! -e "$custom_a/empty"

# Missing --skills-dir argument fails cleanly.
if bash install.sh --skills-dir 2>/dev/null; then
  echo "Expected missing --skills-dir value to fail" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# 3. Online installer (install-online.sh): end-to-end with stubbed curl +
#    real tarball, single Antigravity prompt (no duplicate), --non-interactive,
#    --skills-dir, and partial cp cleanup.
# ---------------------------------------------------------------------------
online_home="$tmp/online home"
online_bin="$tmp/online-bin"
fake_archive_root="$tmp/archive_root"
fake_tarball="$tmp/fake_release.tar.gz"
mkdir -p \
  "$online_home/.gemini/antigravity" \
  "$online_home/.claude" \
  "$online_bin" \
  "$fake_archive_root/skills/demo" \
  "$fake_archive_root/skills/empty" \
  "$fake_archive_root/gemini-extensions/antigravity/.agents/skills/legacy"
printf '#!/bin/sh\nexit 0\n' > "$fake_archive_root/mcp-nanobanana-go"
chmod +x "$fake_archive_root/mcp-nanobanana-go"
echo demo-online > "$fake_archive_root/skills/demo/SKILL.md"
echo legacy > "$fake_archive_root/gemini-extensions/antigravity/.agents/skills/legacy/SKILL.md"
tar -czf "$fake_tarball" -C "$fake_archive_root" .

stub_dir="$tmp/stubs"
mkdir -p "$stub_dir"
cat > "$stub_dir/curl" <<STUB
#!/bin/sh
out=""
while [ \$# -gt 0 ]; do
  case "\$1" in
    -o) out="\$2"; shift 2 ;;
    *) shift ;;
  esac
done
if [ -n "\$out" ]; then
  cp "$fake_tarball" "\$out"
else
  printf '{"tag_name": "mcp-v3.29.0"}\n'
fi
STUB
chmod +x "$stub_dir/curl"

# Non-interactive + explicit --skills-dir installs binaries & custom skills with zero prompts.
online_custom="$tmp/online custom skills"
HOME="$online_home" PATH="$stub_dir:/usr/bin:/bin" \
  bash "$INSTALL_ONLINE_SH" \
    --non-interactive \
    --install-dir "$online_bin" \
    --skills-dir "$online_custom"
test -x "$online_bin/mcp-nanobanana-go"
cmp "$fake_archive_root/skills/demo/SKILL.md" "$online_custom/demo/SKILL.md"
test ! -e "$online_custom/empty"
test ! -e "$online_home/.gemini/skills"
test ! -e "$online_home/.gemini/antigravity/skills"
test ! -e "$online_home/.claude/skills"

# Interactive mode prompts once per detected client (Gemini=n, Antigravity=y,
# Claude=y, Gemini extensions=n) — NO duplicate Antigravity prompt!
online_log="$tmp/online_interactive.log"
printf 'n\ny\ny\nn\n' | HOME="$online_home" PATH="$stub_dir:/usr/bin:/bin" \
  bash "$INSTALL_ONLINE_SH" --install-dir "$online_bin" > "$online_log"
test ! -e "$online_home/.gemini/skills"
cmp "$fake_archive_root/skills/demo/SKILL.md" "$online_home/.gemini/antigravity/skills/demo/SKILL.md"
cmp "$fake_archive_root/skills/demo/SKILL.md" "$online_home/.claude/skills/demo/SKILL.md"
agy_prompts="$(grep -c 'Antigravity' "$online_log" || true)"
if [[ "$agy_prompts" -gt 1 ]]; then
  echo "Expected at most 1 Antigravity prompt in install-online.sh, found $agy_prompts" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# 4. Propagate copy errors & clean up partial dirs through all menu paths
#    (install.sh) and --skills-dir (install.sh & install-online.sh).
# ---------------------------------------------------------------------------
echo new > ../skills/empty/SKILL.md
printf '#!/bin/sh\nmkdir -p "$3"\nprintf partial > "$3/SKILL.md"\nexit 1\n' > "$HOME/go/bin/cp"
chmod +x "$HOME/go/bin/cp"
for choice in 1 0 2; do
  if printf '%s\ny\n' "$choice" | bash install.sh; then
    echo "Expected a failed skill copy to fail installation" >&2
    exit 1
  fi
  test ! -e "$dest/empty"
done

fail_custom="$tmp/fail custom"
if bash install.sh --all --skills-dir "$fail_custom"; then
  echo "Expected failed --skills-dir copy in install.sh to fail" >&2
  exit 1
fi
test ! -e "$fail_custom/demo"

echo "All install.sh and install-online.sh skill tests passed."
