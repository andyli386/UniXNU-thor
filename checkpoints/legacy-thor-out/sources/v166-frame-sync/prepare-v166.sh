#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
previous="$(dirname "$out")/v165-graphics-cellular"
for name in device build-tree patches v158-patches v159-patches v160-patches v161-patches v162-patches v163-patches v164-patches runtime; do
    cp -cRpP "$previous/$name" "$out/$name"
done
for name in thor-v157-stage-patches.py thor-v158-stage-patches.py thor-v159-stage-patches.py thor-v160-stage-patches.py thor-v161-stage-patches.py thor-v162-stage-patches.py thor-v163-stage-patches.py thor-gpu.defconfig verify-copyinstr-v156.py verify-gpu-prep-v156.py restore-times-v161.py kernel-markers.txt; do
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

copy('rewind-xnu.py', 'rewind-xnu.py', [("('v164-patches','xnu'), ", '')])
copy('rebase-derived-v165.py', 'rebase-derived-v166.py',
     [("'v164-frame-modem'", repr(previous.name)), ('retains a v164 path', 'retains a v165 path')])
copy('build-kernel.sh', 'build-kernel.sh', [(previous.name, out.name)])
copy('pack-v165.py', 'pack-v166.py',
     [("previous = out.parent / 'v164-frame-modem'", f"previous = out.parent / '{previous.name}'"),
      ("previous / 'pack-v164.py'", "out.parent / 'v164-frame-modem' / 'pack-v164.py'"),
      ('boot-thor-unixnu-v164-frame-modem.img', 'boot-thor-unixnu-v165-graphics-cellular.img'),
      ('boot-thor-unixnu-v165-graphics-cellular.img\'\nif candidate', 'boot-thor-unixnu-v166-frame-sync.img\'\nif candidate'),
      ('title = "Thor v165 Graphics and Cellular"', 'title = "Thor v166 Frame Sync"'),
      ('title = "Thor v164 Frame and Modem"', 'title = "Thor v165 Graphics and Cellular"'),
      ('pack-v165.', 'pack-v166.'), ('Packed Thor v165', 'Packed Thor v166')])
copy('run-v165.sh', 'run-v166.sh',
     [('v164-frame-modem', 'v165-graphics-cellular'), ('v165.py', 'v166.py')])
verify = (previous / 'verify-v165-kernel.py').read_text()
start = verify.index("root = out.parent / 'v163-fence-pas'")
stop = verify.index('\nlinked =', start)
verify = verify[:start] + verify[stop:]
verify = verify.replace('v165 did not build with the proven v164', 'v166 did not build with the proven v165')
verify = verify.replace('Verified byte-identical v164 source', 'Verified byte-identical v165 source')
verify = verify.replace('v165 linkage', 'v166 linkage')
compile(verify, 'verify-v166-kernel.py', 'exec')
(out / 'verify-v166-kernel.py').write_text(verify)
PY
chmod u+x "$out/build-kernel.sh"
bash -n "$out/run-v166.sh"
touch "$out/isolation.ready"
printf 'v166 build isolation ready\n'
