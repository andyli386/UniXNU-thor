#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
previous="$(dirname "$out")/v166-frame-sync"
for name in device build-tree patches v158-patches v159-patches v160-patches v161-patches v162-patches v163-patches v164-patches v166-patches runtime; do
    cp -cRpP "$previous/$name" "$out/$name"
done
for name in thor-v157-stage-patches.py thor-v158-stage-patches.py thor-v159-stage-patches.py thor-v160-stage-patches.py thor-v161-stage-patches.py thor-v162-stage-patches.py thor-v163-stage-patches.py thor-gpu.defconfig verify-copyinstr-v156.py verify-gpu-prep-v156.py restore-times-v161.py kernel-markers.txt rewind-xnu.py; do
    cp -p "$previous/$name" "$out/$name"
done
for name in drivers patches/xnu; do
    test -L "$out/build-tree/$name"
    unlink "$out/build-tree/$name"
done
/opt/homebrew/bin/python3.13 -I - "$previous" "$out" <<'PY'
from pathlib import Path
import sys

previous, out = map(Path, sys.argv[1:])
for path in ('device', 'device/drivers/PongAdreno', 'device/drivers/NativeUfs',
             'device/drivers/PongPower', 'device/scripts/build-xnu-ipados18.sh',
             'device/mac-build', 'build-tree/.cache/xnu-work', 'build-tree/build'):
    if (out / path).resolve(strict=True) != out / path:
        raise SystemExit(f'Expected isolated build path {path}')
header = out / 'runtime/thor_metal_pool_payload.h'
text = header.read_text()
assert text.count(str(previous) + '/runtime/') == 2
header.write_text(text.replace(str(previous) + '/runtime/', str(out) + '/runtime/'))

def copy(old, new, substitutions):
    text = (previous / old).read_text()
    for before, after in substitutions:
        if before not in text:
            raise SystemExit(f'Missing anchor {before!r} in {old}')
        text = text.replace(before, after)
    if new.endswith('.py'):
        compile(text, new, 'exec')
    (out / new).write_text(text)
copy('rebase-derived-v166.py', 'rebase-derived-v167.py',
     [("'v165-graphics-cellular'", repr(previous.name)), ('retains a v165 path', 'retains a v166 path')])
copy('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
copy('pack-v166.py', 'pack-v167.py', [
    ("previous = out.parent / 'v165-graphics-cellular'", "previous = out.parent / 'v166-frame-sync'"),
    ("template = previous / 'boot-thor-unixnu-v165-graphics-cellular.img'",
     "template = previous / 'boot-thor-unixnu-v166-frame-sync.img'"),
    ("candidate = out / 'boot-thor-unixnu-v166-frame-sync.img'",
     "candidate = out / 'boot-thor-unixnu-v167-frame-pipeline.img'"),
    ('title = "Thor v166 Frame Sync"', 'title = "Thor v167 Frame Pipeline"'),
    ('title = "Thor v165 Graphics and Cellular"', 'title = "Thor v166 Frame Sync"'),
    ('pack-v166.', 'pack-v167.'), ('Packed Thor v166', 'Packed Thor v167')])
copy('run-v166.sh', 'run-v167.sh',
     [('v165-graphics-cellular', 'v166-frame-sync'), ('v166.py', 'v167.py'), ('verify-v166-kernel.py', 'verify-v167-kernel.py')])
copy('verify-v166-kernel.py', 'verify-v167-kernel.py',
     [('v166 did not build with the proven v165', 'v167 did not build with the proven v166'),
      ('Verified byte-identical v165 source', 'Verified byte-identical v166 source'),
      ('Verified integrated v166 Adreno source identities.', 'Verified integrated Adreno source identities.'),
      ("v166-patches/integrated-sources.json", "v167-patches/integrated-sources.json"), ('v166 linkage', 'v167 linkage')])
PY
chmod u+x "$out/build-kernel.sh"
bash -n "$out/run-v167.sh"
touch "$out/isolation.ready"
printf 'v167 build isolation ready\n'
