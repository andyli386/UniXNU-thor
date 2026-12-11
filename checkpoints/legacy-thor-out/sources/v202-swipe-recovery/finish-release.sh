#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
until test -s precompile/status && test -s presentation.ready; do sleep 4; done
test "$(cat precompile/status)" = 0
test -s framebuffer-inputs.json
ls runtime/final-inputs.json > /dev/null
obj=build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG
# Mark just the regenerated production source and the assembler-included payload
# translation unit so even an overlap with the clean prebuild cannot keep an old object.
touch build-tree/.cache/xnu-work/bsd/kern/kern_exec.c build-tree/.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp
/opt/homebrew/bin/python3.13 - "$obj" <<'PY'
from pathlib import Path
import sys
obj=Path(sys.argv[1])
for name in ('kern_exec','MiniIOMobileFramebuffer'):
    found=[*obj.rglob(name+'.o'),*obj.rglob(name+'.cpo')]
    if len(found)!=1:
        raise SystemExit(f'expected one {name} production object, got {found}')
    path=found[0]
    path.unlink()
    path.with_name(path.name+'.json').unlink(missing_ok=True)
PY
./build-kernel.sh final > build-final.log 2>&1
py=/opt/homebrew/bin/python3.13
"$py" -I package-v202.py package gpu > package-A.log
"$py" -I package-v202.py package software > package-B.log
"$py" -I verify-pair.py > verified-pair.json
