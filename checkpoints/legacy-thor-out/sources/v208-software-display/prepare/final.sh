#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
[[ $(cat prepare/clone.status) = 0 ]]
py=/opt/homebrew/bin/python3.13
"$py" -B - <<'PY'
import runpy
from pathlib import Path
mod=runpy.run_path('package-v208.py')
recipe=mod['approved']()
root=Path.cwd()
objects=root/'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
for n in recipe['linked_sources']:
    obj=objects/n
    assert obj.is_file() and obj.resolve().is_relative_to(objects)
    obj.unlink()
    cc=Path(str(obj)+'.json')
    if cc.exists():cc.unlink()
PY
./build-kernel.sh final
cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/
"$py" -B package-v208.py package > packaging.json
"$py" -B package-v208.py verify > verification.json
cmp packaging.json verification.json
