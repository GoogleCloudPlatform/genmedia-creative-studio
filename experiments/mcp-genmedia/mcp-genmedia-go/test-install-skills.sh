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

# Exercise the source installer without building servers or contacting Google Cloud.
set -eu

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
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
cp "$(dirname "$0")/install.sh" "$tmp/src/"
cd "$tmp/src"

# Only offer personal skills if Rovo CLI already has a config directory.
printf '1\ny\n' | bash install.sh
test ! -e "$HOME/.rovo"
mkdir "$HOME/.rovo"
printf '1\nn\n' | bash install.sh
test ! -e "$dest"
printf 'y\n' | bash install.sh --all
test ! -e "$dest"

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

# Propagate copy errors through both menu paths.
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
