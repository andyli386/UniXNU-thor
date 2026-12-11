#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/.."
for n in {1..240}; do if test -e prepare/clone.status; then break; fi; sleep 1; done
test "$(cat prepare/clone.status)" = 0
python3.13 -I prepare/hardware-inputs.py
obj=build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/kern_exec.o
test -s "$obj"
test "$(readlink build-tree/drivers)" = "$PWD/device/drivers"
rm "$obj" "$obj.json"
./build-kernel.sh final
python3.13 -I - <<'PY'
from pathlib import Path
import json
r=Path.cwd()
d=json.loads((r/'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/kern_exec.o.json').read_text().strip().rstrip(','))
assert str(r/'build-tree/.cache/xnu-work/bsd/kern/kern_exec.c')==str(Path(d['file']).resolve()),d['file']
PY
