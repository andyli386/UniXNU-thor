#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
out=$(cd "$(dirname "$0")" && pwd)
old="$(dirname "$out")/v186-cellular"
base="$(dirname "$(dirname "$out")")"
py=/opt/homebrew/bin/python3.13
installer="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
turnip="$out/runtime/libvulkan_freedreno.dylib"
tag=$(cat "$out/runtime/ui-tag.txt")
test -f "$out/isolation.ready"
test -f "$out/v187-patches/inputs.ready"
test -f "$out/runtime/verified.ready"
test ! -f "$out/pack.ready"
cd "$out"
"$py" -I "$out/prepare-runtime-paths.py" "$old" "$out"
if [[ ! -f "$out/kernel/build.ready" ]]; then
    if [[ ! -f "$out/rewind.ready" ]]; then
        "$py" -I "$out/rebase-derived-v187.py"
        "$py" -I "$out/rewind-xnu.py" --restore-times
        touch "$out/rewind.ready"
    fi
    "$out/build-kernel.sh" kernel
fi
"$py" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu \
    --native "$out/kernel/mach.development.pong" --output "$out/kernel/kernel-ipados18-thor.macho" \
    --plan-json "$out/kernel/prelink-thor.json"
"$py" -I "$out/verify-copyinstr-v156.py"
"$py" -I "$out/verify-gpu-prep-v156.py"
"$py" -I "$out/verify-v187-kernel.py" "$out" "$old" "$tag" "$installer" "$turnip"
touch "$out/kernel/verified.ready"
"$py" -I "$out/pack-v187.py"
touch "$out/pack.ready"
