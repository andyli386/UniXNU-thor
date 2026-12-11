#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"
out=$(cd "$(dirname "$0")" && pwd -P)
base=$(cd "$out/../.." && pwd -P)
v199="$out/../v199-menu-display-cellular"
v200="$out/../v200-turnip-ab-candidate"
tree="$v199/build-tree"
backup="$v199/.v199-build-tree-preserved"
work="$out/working-build-tree"
python=/opt/homebrew/bin/python3.13
[[ -s "$v200/BUILD.json" && -s "$v200/kernel/ready.json" && -s "$out/runtime/inputs.json" ]]
[[ ! -e "$out/kernel/kernel-ipados18-thor.macho" && ! -e "$out/used-object-tree" && ! -e "$work" && ! -e "$backup" ]]
cp -cpR "$v200/used-object-tree" "$work"
cp -p "$v199/PONG_BUILD_RESULT.json" "$out/parent-root-report.json"
swap_stage=0
restore() {
    if [[ "$swap_stage" = 2 ]]; then mv "$tree" "$out/used-object-tree"; fi
    if [[ "$swap_stage" -ge 1 ]]; then
        mv "$backup" "$tree"
        cp -p "$out/parent-root-report.json" "$v199/PONG_BUILD_RESULT.json"
    fi
}
trap restore EXIT
mv "$tree" "$backup"
swap_stage=1
mv "$work" "$tree"
swap_stage=2
"$python" - "$out" "$tree" <<'PYSET'
from pathlib import Path
import hashlib,json,shutil,sys
out,tree=map(Path,sys.argv[1:])
for rel,d in [('drivers','drivers'),('patches/xnu','patches/xnu-ipados18')]:
    dest=tree/rel
    assert dest.is_symlink(),dest
    dest.unlink()
    dest.symlink_to(out/'device'/d)
for key,record in json.loads((out/'runtime/inputs.json').read_text())['payloads'].items():
    data=(out/'runtime'/key).read_bytes()
    assert hashlib.sha256(data).hexdigest()==record['sha256'],key
shutil.copyfile(out/'runtime/thor_metal_pool_payload.h',tree/'.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h')
# XNU's object dependencies do not enumerate external assembler .incbin paths.
(tree/'.cache/xnu-work/bsd/kern/kern_exec.c').touch()
objects=tree/'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
for suffix in ('o','o.json'):
    (objects/'bsd/DEVELOPMENT'/('kern_exec.'+suffix)).unlink(missing_ok=True)
PYSET
# Install any additional validated source changes into this build-tree clone.
if [[ -f "$out/apply-capture.py" ]]; then
    "$python" -I "$out/apply-capture.py" "$tree"
fi
for file in "$out/runtime/"*.dylib; do /usr/bin/codesign --verify --strict "$file"; done
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$v199/../v151-balanced-rows/runtime/thor-apps-install"
export THOR_SETTINGS_RUNTIME="$out/runtime/libpong-settings-v185.dylib"
export SKIP_ALL_XNU_PATCHES=1
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
"$python" -I "$out/device/scripts/build-ipados18-pong-macos.py" --jobs 9 --skip-image-verification --tree "$tree" --volume-layout "$v199/../volume-layout.json" --config-path "$out/thor-gpu.defconfig" --artifact-dir "$out/kernel" --thor-ui-runtime "$out/runtime/libpong-ui.dylib" --thor-ui-runtime-tag "$(cat "$out/runtime/ui-tag.txt")"
"$python" -I "$base/UniXNU-pong/scripts/prelink-thor-kernel.py" --gpu --native "$out/kernel/mach.development.pong" --output "$out/kernel/kernel-ipados18-thor.macho" --plan-json "$out/kernel/prelink-thor.json"
"$python" - "$out" <<'PYAUDIT'
from pathlib import Path
import hashlib,json,sys
out=Path(sys.argv[1]); data=(out/'kernel/kernel-ipados18-thor.macho').read_bytes()
receipt=json.loads((out/'runtime/inputs.json').read_text()); offsets={}
for key,val in receipt['payloads'].items():
    p=(out/'runtime'/key).read_bytes()
    assert data.count(p)==1 and hashlib.sha256(p).hexdigest()==val['sha256'],key
    offsets[key]=data.index(p)
d=receipt['pool_path'].encode()
for marker in (b'DYLD_LIBRARY_PATH='+d,d+b'/PongMetalBridge.dylib',d+b'/libvulkan_freedreno.dylib',b'overdue GPU frame retired',b'THOR PAS4 SMP2P: phase='):
    assert marker in data,marker
(out/'kernel/ready.json').write_text(json.dumps({'kernel_sha256':hashlib.sha256(data).hexdigest(),'payload_offsets':offsets,'directory':d.decode()},indent=2)+'\n')
PYAUDIT
