#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
py=/opt/homebrew/bin/python3.13
"$py" -B prepare/record-inputs.py
"$py" -B - <<'PY'
import runpy
runpy.run_path('package-v206.py')['approved']()
PY
./build-kernel.sh final
"$py" -B - <<'PY'
from pathlib import Path
import hashlib, json, shutil, subprocess
root=Path.cwd()
obj=root/'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
for d,fn in (('iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json','iokit/Kernel/MiniIOMobileFramebuffer.cpp'),('bsd/DEVELOPMENT/kern_exec.o.json','bsd/kern/kern_exec.c')):
    cc=json.loads((obj/d).read_text().strip().rstrip(','))
    assert Path(cc['file']).resolve()==root/'build-tree/.cache/xnu-work'/fn,(d,cc['file'])
dest=root/'kernel'
syms=dest/'mach.development.pong.unstripped'
shutil.copy2(obj/syms.name,syms)
files=(syms,dest/'mach.development.pong',dest/'kernel-ipados18-thor.macho')
meta={file.name:dict(sha256=hashlib.sha256(file.read_bytes()).hexdigest(),uuid=subprocess.check_output(['xcrun','dwarfdump','--uuid',str(file)],text=True).split()[1]) for file in files}
assert len({m['uuid'] for m in meta.values()})==1
(dest/'symbols.json').write_text(json.dumps(meta,indent=2)+'\n')
PY
"$py" -B package-v206.py package > packaging.json
"$py" -B package-v206.py verify > verification.json
cmp packaging.json verification.json
