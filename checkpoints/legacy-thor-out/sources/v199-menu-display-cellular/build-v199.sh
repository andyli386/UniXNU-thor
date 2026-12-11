#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
out=$(cd "$(dirname "$0")" && pwd -P)
base=$(cd "$out/../.." && pwd -P)
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$out/../v151-balanced-rows/runtime/thor-apps-install"
export THOR_SETTINGS_RUNTIME="$out/runtime/libpong-settings-v185.dylib"
export SKIP_ALL_XNU_PATCHES=1
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
python=/opt/homebrew/bin/python3.13
for p in "$out/runtime/libpong-ui.dylib" "$out/runtime/PongMetalBridge.dylib" "$out/runtime/libvulkan_freedreno.dylib" "$THOR_SETTINGS_RUNTIME" "$THOR_APP_INSTALLER"; do
    codesign --verify --strict "$p"
done
cmp "$out/runtime/thor_metal_pool_payload.h" "$out/build-tree/.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h"
test "$(shasum -a256 "$out/runtime/PongMetalBridge.dylib" | awk '{print $1}')" = b44ad2fd7a252f26f0afdcdfc4daf488eef7931b4caa7406187628bb07e3aaf9
"$python" -I "$out/device/scripts/build-ipados18-pong-macos.py" --jobs 9 --skip-image-verification --tree "$out/build-tree" --volume-layout "$out/../volume-layout.json" --config-path "$out/thor-gpu.defconfig" --artifact-dir "$out/kernel" --thor-ui-runtime "$out/runtime/libpong-ui.dylib" --thor-ui-runtime-tag "$(cat "$out/runtime/ui-tag.txt")"
"$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu --native "$out/kernel/mach.development.pong" --output "$out/kernel/kernel-ipados18-thor.macho" --plan-json "$out/kernel/prelink-thor.json"
