#!/bin/zsh
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_LEGACY
out="$base/thor-out/v198-scanout-retry-candidate"
mkdir -p "$out/kernel"
export PATH="/opt/homebrew/bin:$PATH"
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
python=/opt/homebrew/bin/python3.13
runtime="$base/thor-out/v196-gpu120-candidate/runtime/libpong-ui.dylib"
tag=$(cat "$base/thor-out/v196-gpu120-candidate/runtime/ui-tag.txt")
"$python" -I "$base/thor-out/v191-ttl-retry-candidate/device/scripts/build-ipados18-pong-macos.py" --jobs 9 --skip-image-verification \
  --tree "$base/thor-out/v191-ttl-retry-candidate/build-tree" --volume-layout "$base/thor-out/volume-layout.json" \
  --config-path "$base/thor-out/v191-ttl-retry-candidate/thor-gpu.defconfig" --artifact-dir "$out/kernel" \
  --thor-ui-runtime "$runtime" --thor-ui-runtime-tag "$tag"
"$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu \
  --native "$out/kernel/mach.development.pong" --output "$out/kernel/kernel-ipados18-thor.macho" \
  --plan-json "$out/kernel/prelink-thor.json"
