#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
out=$(cd "$(dirname "$0")" && pwd)
base=/__THOR_ARCHIVE__/THOR_LEGACY
test "$out" = "$base/thor-out/v188-candidate"
py=/opt/homebrew/bin/python3.13
old="$base/thor-out/v187-cellular"
installer="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
test -f "$out/isolation.ready"
test ! -f "$out/pack.ready"
test ! -e "$out/boot-thor-unixnu-v188-candidate.img"
test ! -e "$out/build-in-progress"
test ! -e "$out/kernel/build.ready"
cd "$out"
"$py" -I "$out/prepare-final-runtime-v188.py"
"$py" -I "$out/rewind-xnu.py" --restore-times > "$out/rewind-v188.log" 2>&1
"$out/build-kernel.sh" kernel > "$out/build-v188.log" 2>&1
"$py" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu \
  --native "$out/kernel/mach.development.pong" --output "$out/kernel/kernel-ipados18-thor.macho" \
  --plan-json "$out/kernel/prelink-thor.json" > "$out/prelink-v188.log" 2>&1
tag=$(cat "$out/runtime/ui-tag.txt")
(
  "$py" -I "$out/verify-copyinstr-v156.py"
  "$py" -I "$out/verify-gpu-prep-v156.py"
  "$py" -I "$out/verify-v188-kernel.py" "$out" "$old" "$tag" "$installer" "$out/runtime/libvulkan_freedreno.dylib"
  "$py" -I "$out/audit-release-code.py"
  "$py" -I "$out/verify-v188-embedded.py"
) > "$out/verify-v188.log" 2>&1
touch "$out/kernel/verified.ready"
"$py" -I "$out/pack-v188.py" > "$out/package-v188.log" 2>&1
touch "$out/pack.ready"
"$py" -I "$out/finish-v188.py"
