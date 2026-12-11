#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
out=$(cd "$(dirname "$0")" && pwd)
old="$(dirname "$out")/v163-fence-pas"
test ! -e "$out/isolation.ready"
test -f "$old/pack.ready"
shasum -a 256 -c "$old/image.sha256"
for name in device build-tree patches v158-patches v159-patches v160-patches v161-patches v162-patches v163-patches runtime; do
    cp -cRpP "$old/$name" "$out/$name"
done
for f in thor-v157-stage-patches.py thor-v158-stage-patches.py thor-v159-stage-patches.py thor-v160-stage-patches.py thor-v161-stage-patches.py thor-v162-stage-patches.py thor-v163-stage-patches.py thor-gpu.defconfig verify-copyinstr-v156.py verify-gpu-prep-v156.py restore-times-v161.py kernel-markers.txt; do
    cp -p "$old/$f" "$out/$f"
done
mkdir "$out/kernel" "$out/v164-patches"
for name in drivers patches/xnu; do
    test -L "$out/build-tree/$name"
    unlink "$out/build-tree/$name"
done
py=/opt/homebrew/bin/python3.13
"$py" -I - "$old" "$out" <<'PY'
import os
from pathlib import Path
import re
import sys

old, out = map(Path, sys.argv[1:])
for path in ('device', 'device/drivers/PongAdreno', 'device/drivers/NativeUfs',
             'device/drivers/PongPower', 'device/scripts/build-xnu-ipados18.sh',
             'device/mac-build', 'build-tree/.cache/xnu-work', 'build-tree/build'):
    if (out / path).resolve(strict=True) != out / path:
        raise SystemExit(f'Expected isolated build path {path}')
header = out / 'runtime/thor_metal_pool_payload.h'
text = header.read_text()
if text.count(str(old) + '/runtime/') != 2:
    raise SystemExit('Expected both known embedded signed runtime paths')
header.write_text(text.replace(str(old) + '/runtime/', str(out) + '/runtime/'))

def write(file, text):
    p = out / file
    p.write_text(text)
    if p.suffix == '.py':
        compile(text, str(p), 'exec')

text = (old / 'rewind-xnu.py').read_text()
anchor = "steps = [('v162-patches','xnu')"
assert text.count(anchor) == 1
write('rewind-xnu.py', text.replace(anchor, "steps = [('v163-patches','xnu'), ('v162-patches','xnu')"))

text = (old / 'rebase-derived-v163.py').read_text()
assert text.count("'v162-switcher-rfs'") == 1
write('rebase-derived-v164.py', text.replace("'v162-switcher-rfs'", "'v163-fence-pas'").replace('retains a v162 path', 'retains a v163 path'))

text = (old / 'thor-v163-stage-patches.py').read_text()
text = text.replace('v163', 'v164').replace('v162-switcher-rfs','v163-fence-pas').replace('copies of the v162 sources', 'copies of the v163 sources')
write('thor-v164-stage-patches.py', text)

text = (old / 'build-kernel.sh').read_text()
write('build-kernel.sh', text.replace('v163-fence-pas','v164-frame-modem'))

text = (old / 'pack-v163.py').read_text().replace('v163','v164').replace('v162','v163')
text = text.replace('Thor v163 Switcher and RFS','Thor v163 Fence and PAS')
text = text.replace('Thor v164 Fence and PAS','Thor v164 Frame and Modem')
write('pack-v164.py',text)

text = (old / 'verify-v163-kernel.py').read_text().replace("v163 did not build with the proven v162","v164 did not build with the proven v163")
text = text.replace('Verified byte-identical v162','Verified byte-identical v163')
text = text.replace('Expected linked v163','Expected linked v164').replace('Failed v163 linkage','Failed v164 linkage').replace('Verified v163 linkage','Verified v164 linkage')
text = text.replace("plan = json.loads((out / 'v163-patches/plan.json').read_text())\nif plan.get('ufs'):\n    required.add('_pong_thor_modem_fw_preflight')", "required.add('_pong_thor_modem_fw_preflight')")
write('verify-v164-kernel.py',text)

text = (old / 'build-v163.sh').read_text().replace('v163','v164').replace('v164-fence-pas','v164-frame-modem')
text = text.replace('v162-switcher-rfs','v163-fence-pas')
text = text.replace('test -f "$out/core/build.ready"','test -f "$out/isolation.ready"')
write('build-v164.sh',text)

text = (old / 'temporary-boot-v163.sh').read_text().replace('v163','v164').replace('v164-fence-pas','v164-frame-modem')
write('temporary-boot-v164.sh',text)
PY
chmod u+x "$out/build-kernel.sh" "$out/build-v164.sh"
bash -n "$out/build-v164.sh" "$out/temporary-boot-v164.sh"
touch "$out/isolation.ready"
printf 'v164 source isolation ready\n'
