#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
previous="$(dirname "$out")/v168-frame-latency"
for name in device build-tree patches v158-patches v159-patches v160-patches v161-patches v162-patches v163-patches v164-patches v166-patches v167-patches v168-patches runtime; do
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
copy('rebase-derived-v168.py', 'rebase-derived-v169.py',
     [("'v167-frame-pipeline'", repr(previous.name)), ('retains a v167 path', 'retains a v168 path')])
copy('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
copy('pack-v168.py', 'pack-v169.py', [
    ("previous = out.parent / 'v167-frame-pipeline'", "previous = out.parent / 'v168-frame-latency'"),
    ("template = previous / 'boot-thor-unixnu-v167-frame-pipeline.img'",
     "template = previous / 'boot-thor-unixnu-v168-frame-latency.img'"),
    ("candidate = out / 'boot-thor-unixnu-v168-frame-latency.img'",
     "candidate = out / 'boot-thor-unixnu-v169-freeze-recovery.img'"),
    ('title = "Thor v168 Frame Latency"', 'title = "Thor v169 Freeze Recovery"'),
    ('title = "Thor v167 Frame Pipeline"', 'title = "Thor v168 Frame Latency"'),
    ('pack-v168.', 'pack-v169.'), ('Packed Thor v168', 'Packed Thor v169')])
copy('run-v168.sh', 'run-v169.sh',
     [('v167-frame-pipeline', 'v168-frame-latency'), ('v168.py', 'v169.py'), ('verify-v168-kernel.py', 'verify-v169-kernel.py')])
copy('verify-v168-kernel.py', 'verify-v169-kernel.py',
     [('v168 did not build with the proven v167', 'v169 did not build with the proven v168'),
      ('Verified byte-identical v167 source', 'Verified byte-identical v168 source'),
      ("v168-patches/integrated-sources.json", "v169-patches/integrated-sources.json"), ('v168 linkage', 'v169 linkage')])
copy('temporary-boot-v168.sh', 'temporary-boot-v169.sh',
     [(previous.name, out.name), ('v168', 'v169')])
copy('build-and-boot-v168.sh', 'build-and-boot-v169.sh',
     [('v168-frame-latency', 'v169-freeze-recovery'), ('v168', 'v169')])
PY
chmod u+x "$out/build-kernel.sh"
bash -n "$out/run-v169.sh" "$out/temporary-boot-v169.sh" "$out/build-and-boot-v169.sh"
touch "$out/isolation.ready"
printf 'v169 build isolation ready\n'
