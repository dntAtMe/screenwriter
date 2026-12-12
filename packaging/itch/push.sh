#!/usr/bin/env bash
# Upload a release's downloads to itch.io with butler (itch.io's upload tool).
#
#   ITCH_GAME=yourname/screenwriter BUTLER_API_KEY=… packaging/itch/push.sh <folder of release files> <version>
#
# One itch.io channel per platform; itch.io tags each upload's platform from the channel name.
set -euo pipefail
dir=$1
version=$2
: "${ITCH_GAME:?set ITCH_GAME, e.g. yourname/screenwriter}"
: "${BUTLER_API_KEY:?set BUTLER_API_KEY (itch.io → Settings → API keys)}"

if ! command -v butler >/dev/null; then
  bin="${RUNNER_TEMP:-$(mktemp -d)}/butler"
  mkdir -p "$bin"
  curl -sSfL -o "$bin/butler.zip" https://broth.itch.zone/butler/linux-amd64/LATEST/archive/default
  unzip -oq "$bin/butler.zip" -d "$bin" && chmod +x "$bin/butler"
  PATH="$bin:$PATH"
fi
butler -V

push() {  # channel, file pattern
  local file
  file=$(compgen -G "$dir/$2" | head -1 || true)
  if [ -z "$file" ]; then
    echo "no $2 in $dir — skipping $1"
    return
  fi
  local stage
  stage=$(mktemp -d)
  cp "$file" "$stage/"
  butler push "$stage" "$ITCH_GAME:$1" --userversion "$version"
}

push macos-arm64 "Screenwriter-*-macos-arm64.dmg"
push macos-intel "Screenwriter-*-macos-intel.dmg"
push windows-x64 "Screenwriter-*-windows-x64-setup.exe"
push windows-x64-portable "Screenwriter-*-windows-x64-portable.zip"
push linux-x86_64 "Screenwriter-*-linux-x86_64.AppImage"
