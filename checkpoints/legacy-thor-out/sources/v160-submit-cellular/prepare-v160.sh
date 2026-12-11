#!/bin/bash
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_LEGACY
old="$base/thor-out/v159-fence-modem"
out="$base/thor-out/v160-submit-cellular"
test ! -e "$out/isolation.ready"
cp -cRpP "$old/device" "$out/device"
cp -cRpP "$old/build-tree" "$out/build-tree"
for name in patches v158-patches v159-patches runtime; do cp -cRpP "$old/$name" "$out/$name"; done
for name in thor-v157-stage-patches.py thor-v158-stage-patches.py thor-v159-stage-patches.py thor-gpu.defconfig verify-copyinstr-v156.py verify-gpu-prep-v156.py; do cp -p "$old/$name" "$out/$name"; done
mkdir -p "$out/kernel" "$out/core" "$out/v160-patches"
for name in drivers patches/xnu; do
    test -L "$out/build-tree/$name"
    unlink "$out/build-tree/$name"
done
test ! -L "$out/device/drivers/PongAdreno"
test ! -L "$out/device/drivers/PongPower"
test ! -L "$out/device/scripts/build-pong-power-native.py"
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
for name, key in (('v159-patches','xnu'),('v158-patches','xnu'),('patches',None)):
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
first=body.index('python3 - "$ROOT/../source-times-v159.json"')
last=body.index('PY_V159_SOURCE_TIMES\n',first)+len('PY_V159_SOURCE_TIMES\n')
hook='''if [ -s "$ROOT/../v160-patches/sources.json" ]; then
  python3 "$ROOT/../thor-v160-stage-patches.py" xnu
fi
if [ -s "$ROOT/../source-times-v160.json" ]; then
  python3 "$ROOT/../restore-times-v160.py" "$ROOT"
fi
'''
script.write_text(body[:first]+hook+body[last:])
header=out/'runtime/thor_metal_pool_payload.h'
assert 'v159-fence-modem/runtime/' in header.read_text()
header.write_text(header.read_text().replace('v159-fence-modem/runtime/','v160-submit-cellular/runtime/'))
PY
touch "$out/isolation.ready"
printf 'v160 source isolation ready\n'
export PONG_ADRENO_FIRMWARE="$base/pong-work/private-inputs/thor-adreno730"
export THOR_APP_INSTALLER="$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
unset THOR_PERSONA_LAUNCHD THOR_PERSONA_LAUNCHD_SOURCE
"$p" -I "$out/device/scripts/build-ipados18-pong-macos.py" --jobs 9 --skip-image-verification \
    --tree "$out/build-tree" --volume-layout "$base/thor-out/volume-layout.json" \
    --config-path "$out/thor-gpu.defconfig" --artifact-dir "$out/core" \
    --thor-ui-runtime "$out/runtime/libpong-ui.dylib" --thor-ui-runtime-tag "$(cat "$out/runtime/ui-tag.txt")"
touch "$out/core/baseline.ready"
