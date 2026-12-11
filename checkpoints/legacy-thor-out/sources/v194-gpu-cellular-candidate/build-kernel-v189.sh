#!/bin/bash
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_LEGACY
out=$(cd "$(dirname "$0")" && pwd)
test "$out" = "$base/thor-out/v189-cellular-candidate"
dest="$out/$1"
test -e "$out/isolation.ready"
test ! -e "$dest/build.ready"
mkdir "$out/build-in-progress"
trap 'rmdir "$out/build-in-progress"' EXIT

export PATH="/opt/homebrew/bin:$PATH"
export SKIP_ALL_XNU_PATCHES=1
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
python=/opt/homebrew/bin/python3.13
runtime="$out/runtime/libpong-ui.dylib"
export THOR_SETTINGS_RUNTIME="$out/runtime/libpong-settings-v185.dylib"
bridge="$out/runtime/PongMetalBridge.dylib"
tag="$(cat "$out/runtime/ui-tag.txt")"
for file in "$THOR_APP_INSTALLER" "$runtime" "$bridge" "$THOR_SETTINGS_RUNTIME"; do
  /usr/bin/codesign --verify --strict "$file"
done
xcrun dyld_info -validate_only "$THOR_SETTINGS_RUNTIME"
"$python" -I "$out/device/scripts/build-ipados18-pong-macos.py" --jobs 9 --skip-image-verification \
  --tree "$out/build-tree" --volume-layout "$base/thor-out/volume-layout.json" \
  --config-path "$out/thor-gpu.defconfig" --artifact-dir "$dest" \
  --thor-ui-runtime "$runtime" --thor-ui-runtime-tag "$tag"
touch "$dest/build.ready"
