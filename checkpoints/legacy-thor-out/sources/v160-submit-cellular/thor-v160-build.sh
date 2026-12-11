#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
base=/__THOR_ARCHIVE__/THOR_LEGACY
old="$base/thor-out/v159-fence-modem"
test "$out" = "$base/thor-out/v160-submit-cellular"
test -e "$out/core/baseline.ready"
test ! -e "$out/kernel/verified.ready"
lock="$out/build-in-progress"
mkdir "$lock"
trap 'rmdir "$lock"' EXIT

export PATH="/opt/homebrew/bin:$PATH"
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
python=/opt/homebrew/bin/python3.13
runtime="$out/runtime/libpong-ui.dylib"
bridge="$out/runtime/PongMetalBridge.dylib"
tag="$(cat "$out/runtime/ui-tag.txt")"
/usr/bin/codesign --verify --strict "$THOR_APP_INSTALLER"
/usr/bin/codesign --verify --strict "$runtime"
/usr/bin/codesign --verify --strict "$bridge"

if [[ ${1:-} != --verify-only ]]; then
  "$python" -I "$out/thor-v160-stage-patches.py" adreno power
  "$python" -I "$out/device/scripts/build-ipados18-pong-macos.py" --jobs 9 --skip-image-verification \
      --tree "$out/build-tree" --volume-layout "$base/thor-out/volume-layout.json" \
      --config-path "$out/thor-gpu.defconfig" --artifact-dir "$out/kernel" \
      --thor-ui-runtime "$runtime" --thor-ui-runtime-tag "$tag"
  "$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu \
      --native "$out/kernel/mach.development.pong" \
      --output "$out/kernel/kernel-ipados18-thor.macho" --plan-json "$out/kernel/prelink-thor.json"
fi
"$python" -I "$out/verify-copyinstr-v156.py"
"$python" -I "$out/verify-gpu-prep-v156.py"
/usr/bin/nm -j "$out/kernel/mach.development.pong" > "$out/kernel/symbols.txt"
for symbol in _sched_edge_dispatch _pong_cpu_preferred_idle_mask _thor_switcher_trace_arm _thor_switcher_producer_record; do
    grep -qx "$symbol" "$out/kernel/symbols.txt"
done
"$python" "$out/verify-v160-kernel.py" "$out" "$old" "$tag" "$THOR_APP_INSTALLER"
touch "$out/kernel/verified.ready"
