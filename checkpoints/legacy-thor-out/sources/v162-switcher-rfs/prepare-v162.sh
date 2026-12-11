#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
base=/__THOR_ARCHIVE__/THOR_LEGACY
old="$base/thor-out/v161-motion-rfs"
out=$(cd "$(dirname "$0")" && pwd)
test "$out" = "$base/thor-out/v162-switcher-rfs"
test ! -e "$out/isolation.ready"
for name in device build-tree patches v158-patches v159-patches v160-patches v161-patches runtime; do
  cp -cRpP "$old/$name" "$out/$name"
done
for file in thor-v157-stage-patches.py thor-v158-stage-patches.py thor-v159-stage-patches.py thor-v160-stage-patches.py thor-v161-stage-patches.py thor-gpu.defconfig verify-copyinstr-v156.py verify-gpu-prep-v156.py verify-v161-kernel.py restore-times-v161.py kernel-markers.txt; do
  cp -p "$old/$file" "$out/$file"
done
mkdir -p "$out/kernel" "$out/core" "$out/v162-patches"
for name in drivers patches/xnu; do
  test -L "$out/build-tree/$name"
  unlink "$out/build-tree/$name"
done
python=/opt/homebrew/bin/python3.13
"$python" -I - "$old" "$out" <<'PY'
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import sys
old, out = map(Path, sys.argv[1:])
tree = out / 'build-tree'
work = tree / '.cache/xnu-work'
for path in ('device', 'device/drivers/PongAdreno', 'device/drivers/NativeUfs',
             'device/drivers/PongPower', 'device/scripts/build-xnu-ipados18.sh',
             'device/mac-build', 'build-tree/.cache/xnu-work'):
    assert (out / path).resolve(strict=True) == out / path, path
for name in ('ios-obj', 'ios-sym', 'ios-dst'):
    target = tree / 'build/xnu' / name
    assert not target.is_symlink()
    if target.exists():
        shutil.rmtree(target)
header = out / 'runtime/thor_metal_pool_payload.h'
text = header.read_text()
assert text.count(str(old)) == 1
header.write_text(text.replace(str(old), str(out)))
PY
touch "$out/isolation.ready"
printf 'v162 isolated workspace ready\n'
