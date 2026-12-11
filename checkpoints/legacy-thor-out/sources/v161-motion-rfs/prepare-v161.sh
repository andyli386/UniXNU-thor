#!/bin/bash
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_LEGACY
old="$base/thor-out/v160-submit-cellular"
out="$base/thor-out/v161-motion-rfs"
test ! -e "$out/isolation.ready"
cp -cRpP "$old/device" "$out/device"
cp -cRpP "$old/build-tree" "$out/build-tree"
for name in patches v158-patches v159-patches v160-patches runtime; do cp -cRpP "$old/$name" "$out/$name"; done
for name in thor-v157-stage-patches.py thor-v158-stage-patches.py thor-v159-stage-patches.py thor-v160-stage-patches.py thor-gpu.defconfig verify-copyinstr-v156.py verify-gpu-prep-v156.py; do cp -p "$old/$name" "$out/$name"; done
mkdir -p "$out/kernel" "$out/core" "$out/v161-patches"
for name in drivers patches/xnu; do
    test -L "$out/build-tree/$name"
    unlink "$out/build-tree/$name"
done
test ! -L "$out/device/drivers/PongAdreno"
test ! -L "$out/device/drivers/PongPower"
test ! -L "$out/device/scripts/build-pong-power-native.py"
ufs="$out/device/drivers/NativeUfs"
ufs_script="$out/device/scripts/build-pong-ufs-ipados18-macos.py"
test -L "$ufs"
test -L "$ufs_script"
ufs_src=$(/opt/homebrew/bin/python3.13 -c 'from pathlib import Path; from sys import argv; print(Path(argv[1]).resolve(strict=True))' "$ufs")
ufs_script_src=$(/opt/homebrew/bin/python3.13 -c 'from pathlib import Path; from sys import argv; print(Path(argv[1]).resolve(strict=True))' "$ufs_script")
unlink "$ufs"
unlink "$ufs_script"
cp -cRpP "$ufs_src" "$ufs"
cp -p "$ufs_script_src" "$ufs_script"
device_cache="$out/device/mac-build"
abi=$(/opt/homebrew/bin/python3.13 -c 'from pathlib import Path; from sys import argv; print((Path(argv[1])/"storage-abi18").resolve(strict=True))' "$device_cache")
test -L "$device_cache"
unlink "$device_cache"
mkdir "$device_cache"
cp -cRpP "$abi" "$device_cache/storage-abi18"
for name in prepare-ipados18-storage.py bind-ipados18-storage.py; do
   script="$out/device/scripts/$name"
   test -L "$script"
   source=$(/opt/homebrew/bin/python3.13 -c 'from pathlib import Path; from sys import argv; print(Path(argv[1]).resolve(strict=True))' "$script")
   unlink "$script"
   cp -p "$source" "$script"
done
export PATH="/opt/homebrew/bin:$PATH"
p=/opt/homebrew/bin/python3.13
"$p" -I - "$out" <<'PY'
from pathlib import Path
import hashlib, json, shutil, subprocess, sys
out=Path(sys.argv[1])
tree=out/'build-tree'
work=tree/'.cache/xnu-work'
def check(path, values):
    for name, value in values.items():
        assert hashlib.sha256((path/name).read_bytes()).hexdigest()==value, name
for name, key in (('v160-patches','xnu'),('v159-patches','xnu'),('v158-patches','xnu'),('patches',None)):
    folder=out/name
    data=json.loads((folder/'sources.json').read_text())
    record=data[key] if key else data
    check(work,record['after'])
    check(folder,record['patches'])
    for patch in reversed(tuple(record['patches'])):
        cmd=['git','-C',str(work),'apply','--reverse']
        subprocess.run(cmd+['--check',str(folder/patch)],check=True)
        subprocess.run(cmd+[str(folder/patch)],check=True)
    check(work,record['before'])
for name in ('ios-obj','ios-sym','ios-dst'):
    d=tree/'build/xnu'/name
    assert not d.is_symlink()
    if d.exists():
        shutil.rmtree(d)
script=out/'device/scripts/build-xnu-ipados18.sh'
assert not script.is_symlink()
body=script.read_text()
previous='if [ -s "$ROOT/../source-times-v160.json" ]; then\n  python3 "$ROOT/../restore-times-v160.py" "$ROOT"\nfi\n'
hook='if [ -s "$ROOT/../v161-patches/sources.json" ]; then\n  python3 "$ROOT/../thor-v161-stage-patches.py" xnu\nfi\nif [ -s "$ROOT/../source-times-v161.json" ]; then\n  python3 "$ROOT/../restore-times-v161.py" "$ROOT"\nfi\n'
assert body.count(previous)==1
script.write_text(body.replace(previous,hook))
header=out/'runtime/thor_metal_pool_payload.h'
assert 'v160-submit-cellular/runtime/' in header.read_text()
header.write_text(header.read_text().replace('v160-submit-cellular/runtime/','v161-motion-rfs/runtime/'))
PY
touch "$out/isolation.ready"
printf 'v161 source isolation ready\n'
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
"$p" -I "$out/device/scripts/build-ipados18-pong-macos.py" --jobs 9 --skip-image-verification \
    --tree "$out/build-tree" --volume-layout "$base/thor-out/volume-layout.json" \
    --config-path "$out/thor-gpu.defconfig" --artifact-dir "$out/core" \
    --thor-ui-runtime "$out/runtime/libpong-ui.dylib" --thor-ui-runtime-tag "$(cat "$out/runtime/ui-tag.txt")"
touch "$out/core/baseline.ready"
