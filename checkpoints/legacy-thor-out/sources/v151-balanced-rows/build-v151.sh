#!/usr/bin/env bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
base=$(cd "$out/../.." && pwd)
cd "$base"
export PATH="/opt/homebrew/bin:$PATH"
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$out/runtime/thor-apps-install"
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
python=/opt/homebrew/bin/python3.13
device="$base/thor-out/v112-app-present/device"
layout="$base/thor-out/volume-layout.json"
config="$base/thor-out/v80/thor-gpu.defconfig"
/usr/bin/codesign --verify --strict "$THOR_APP_INSTALLER"
/usr/bin/codesign --verify --strict "$out/runtime/libpong-ui.dylib"
"$python" -I "$device/scripts/build-ipados18-pong-macos.py" --jobs 8 --skip-image-verification \
  --tree "${THOR_V151_BUILD_TREE:-$base/thor-out/v112-app-present/build-tree}" \
  --volume-layout "$layout" --config-path "$config" --artifact-dir "$out/kernel" \
  --thor-ui-runtime "$out/runtime/libpong-ui.dylib" --thor-ui-runtime-tag v151-balanced-rows
"$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu \
  --native "$out/kernel/mach.development.pong" \
  --output "$out/kernel/kernel-ipados18-thor.macho" --plan-json "$out/kernel/prelink-thor.json"
"$python" -I "$out/verify-copyinstr-v151.py"
"$python" -I "$out/verify-gpu-prep-v151.py"
bash "$out/pack-v151.sh"
