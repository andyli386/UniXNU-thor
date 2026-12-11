#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
previous="$(dirname "$out")/v169-freeze-recovery"
for name in device build-tree patches v158-patches v159-patches v160-patches v161-patches v162-patches v163-patches v164-patches v166-patches v167-patches v168-patches v169-patches runtime; do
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
copy('rebase-derived-v169.py', 'rebase-derived-v170.py',
     [("'v168-frame-latency'", repr(previous.name)), ('retains a v168 path', 'retains a v169 path')])
copy('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
copy('pack-v169.py', 'pack-v170.py', [
    ("previous = out.parent / 'v168-frame-latency'", "previous = out.parent / 'v169-freeze-recovery'"),
    ("template = previous / 'boot-thor-unixnu-v168-frame-latency.img'",
     "template = previous / 'boot-thor-unixnu-v169-freeze-recovery.img'"),
    ("candidate = out / 'boot-thor-unixnu-v169-freeze-recovery.img'",
     "candidate = out / 'boot-thor-unixnu-v170-session-progress.img'"),
    ('title = "Thor v169 Freeze Recovery"', 'title = "Thor v170 Session Progress"'),
    ('title = "Thor v168 Frame Latency"', 'title = "Thor v169 Freeze Recovery"'),
    ('pack-v169.', 'pack-v170.'), ('Packed Thor v169', 'Packed Thor v170')])
copy('run-v169.sh', 'run-v170.sh',
     [('v168-frame-latency', 'v169-freeze-recovery'), ('v169.py', 'v170.py'), ('verify-v169-kernel.py', 'verify-v170-kernel.py')])
copy('verify-v169-kernel.py', 'verify-v170-kernel.py',
     [('v169 did not build with the proven v168', 'v170 did not build with the proven v169'),
      ('Verified byte-identical v168 source', 'Verified byte-identical v169 source'),
      ("v169-patches/integrated-sources.json", "v170-patches/integrated-sources.json"), ('v169 linkage', 'v170 linkage')])
copy('temporary-boot-v169.sh', 'temporary-boot-v170.sh', [(previous.name, out.name), ('v169', 'v170')])
copy('build-and-boot-v169.sh', 'build-and-boot-v170.sh', [(previous.name, out.name), ('v169', 'v170')])
PY
chmod u+x "$out/build-kernel.sh"
bash -n "$out/run-v170.sh" "$out/temporary-boot-v170.sh" "$out/build-and-boot-v170.sh"
touch "$out/isolation.ready"
printf 'v170 build isolation ready\n'
