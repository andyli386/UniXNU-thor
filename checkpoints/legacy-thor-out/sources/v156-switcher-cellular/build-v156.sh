#!/usr/bin/env bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
base=$(cd "$out/../.." && pwd)
cd "$base"
export PATH="/opt/homebrew/bin:$PATH"
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$out/../v151-balanced-rows/runtime/thor-apps-install"
runtime="$out/runtime/libpong-ui.dylib"
if ! test -f "$runtime"; then runtime="$out/../v155-input-latency/runtime/libpong-ui.dylib"; fi
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
python=/opt/homebrew/bin/python3.13
device="$base/thor-out/v112-app-present/device"
layout="$base/thor-out/volume-layout.json"
config="$base/thor-out/v80/thor-gpu.defconfig"
/usr/bin/codesign --verify --strict "$THOR_APP_INSTALLER"
/usr/bin/codesign --verify --strict "$runtime"
"$python" -I "$device/scripts/build-ipados18-pong-macos.py" --jobs 8 --skip-image-verification \
  --tree "${THOR_V156_BUILD_TREE:-$base/thor-out/v112-app-present/build-tree}" \
  --volume-layout "$layout" --config-path "$config" --artifact-dir "$out/kernel" \
  --thor-ui-runtime "$runtime" --thor-ui-runtime-tag v156-switcher-cellular
"$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu \
  --native "$out/kernel/mach.development.pong" \
  --output "$out/kernel/kernel-ipados18-thor.macho" --plan-json "$out/kernel/prelink-thor.json"
"$python" -I "$out/verify-copyinstr-v156.py"
"$python" -I "$out/verify-gpu-prep-v156.py"
/usr/bin/nm -j "$out/kernel/mach.development.pong" > "$out/kernel/symbols.txt"
grep -qx _sched_edge_dispatch "$out/kernel/symbols.txt"
grep -qx _pong_cpu_preferred_idle_mask "$out/kernel/symbols.txt"
bash "$out/pack-v156.sh"
