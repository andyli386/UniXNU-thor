#!/bin/bash
# Incremental build at the same absolute OBJROOT as the validated v199 input.
# The already linked v199 artifacts and its original tree are preserved.
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
out=$(cd "$(dirname "$0")" && pwd -P)
base=$(cd "$out/../.." && pwd -P)
parent="$out/../v199-menu-display-cellular"
tree="$parent/build-tree"
backup="$parent/.v199-build-tree-preserved"
work="$out/working-build-tree"
result="$parent/PONG_BUILD_RESULT.json"
python=/opt/homebrew/bin/python3.13
[[ -s "$parent/BUILD.json" && -s "$parent/kernel/kernel-ipados18-thor.macho" && ! -e "$out/kernel/kernel-ipados18-thor.macho" ]]
[[ ! -e "$work" && ! -e "$backup" && ! -e "$out/used-object-tree" ]]
"$python" -I "$parent/verify-v199.py" > "$out/parent-verified.json"
/usr/bin/codesign --verify --strict "$out/runtime/libvulkan_freedreno.dylib"
test "$(shasum -a256 "$out/runtime/libvulkan_freedreno.dylib" | awk '{print $1}')" = 777a99d6a9619629147ce96ef2aec6985c81a53427cf7fdbcc07179c0d07a9de
cp -cpR "$tree" "$work"
cp -p "$result" "$out/parent-build-result.json"
swap_stage=0
restore() {
    if [[ "$swap_stage" = 2 ]]; then
        mv "$tree" "$out/used-object-tree"
    fi
    if [[ "$swap_stage" -ge 1 ]]; then
        mv "$backup" "$tree"
        cp -p "$out/parent-build-result.json" "$result"
    fi
}
trap restore EXIT
mv "$tree" "$backup"
swap_stage=1
mv "$work" "$tree"
swap_stage=2
cp "$out/runtime/thor_metal_pool_payload.h" "$tree/.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h"
# The assembler reads .incbin; these paths are not tracked by XNU's normal .d file.
touch "$tree/.cache/xnu-work/bsd/kern/kern_exec.c"
objdir="$tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT"
rm -f "$objdir/kern_exec.o" "$objdir/kern_exec.o.json"
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$parent/../v151-balanced-rows/runtime/thor-apps-install"
export THOR_SETTINGS_RUNTIME="$parent/runtime/libpong-settings-v185.dylib"
export SKIP_ALL_XNU_PATCHES=1
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
"$python" -I "$parent/device/scripts/build-ipados18-pong-macos.py" --jobs 9 --skip-image-verification --tree "$tree" --volume-layout "$parent/../volume-layout.json" --config-path "$parent/thor-gpu.defconfig" --artifact-dir "$out/kernel" --thor-ui-runtime "$parent/runtime/libpong-ui.dylib" --thor-ui-runtime-tag "$(cat "$parent/runtime/ui-tag.txt")"
"$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu --native "$out/kernel/mach.development.pong" --output "$out/kernel/kernel-ipados18-thor.macho" --plan-json "$out/kernel/prelink-thor.json"
"$python" - "$out" <<'PYVERIFY'
from pathlib import Path
import hashlib,json,sys
o=Path(sys.argv[1]); k=(o/'kernel/kernel-ipados18-thor.macho').read_bytes()
t=(o/'runtime/libvulkan_freedreno.dylib').read_bytes()
m=(o/'runtime/PongMetalBridge.dylib').read_bytes()
old=(o.parent/'v199-menu-display-cellular/runtime/libvulkan_freedreno.dylib').read_bytes()
assert k.count(t)==1 and k.count(m)==1 and old not in k
directory=b'/private/var/thor-metal-pool-v200-777a99d6a9619629'
for string in (b'DYLD_LIBRARY_PATH='+directory,directory+b'/PongMetalBridge.dylib',directory+b'/libvulkan_freedreno.dylib',b'overdue GPU frame retired',b'THOR PAS4 SMP2P: phase='):
    assert string in k,string
(o/'kernel/ready.json').write_text(json.dumps({'kernel_sha256':hashlib.sha256(k).hexdigest(),'turnip_offset':k.index(t),'bridge_offset':k.index(m),'directory':directory.decode()},indent=2)+'\n')
PYVERIFY
