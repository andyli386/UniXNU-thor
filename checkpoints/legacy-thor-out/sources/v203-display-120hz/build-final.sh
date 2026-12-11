#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")"
py=/opt/homebrew/bin/python3.13
"$py" - <<'PY'
from pathlib import Path
import hashlib,json,os
root=Path.cwd()
ancestor=root.parent/'v202-swipe-recovery'
source=root/'build-tree/.cache/xnu-work'
obj=root/'build-tree/build/xnu/ios-obj'
inputs=json.loads((root/'release-inputs.json').read_bytes())
for rel,record in inputs['sources'].items():
    assert hashlib.sha256((source/rel).read_bytes()).hexdigest()==record['candidate_sha256'], rel
# configure emits Makefiles with absolute source names, and XNU make can
# otherwise compile the original TU even with the object itself removed.
for p in obj.rglob('*'):
    if p.is_symlink() or not p.is_file():
        continue
    if p.name not in ('Makefile','.CFLAGS','.CXXFLAGS','.ASFLAGS') and p.suffix not in ('.d','.cpd','.json','.filelist','.mk','.inc','.rsp','.h'):
        continue
    data=p.read_bytes()
    if str(ancestor).encode() not in data:
        continue
    before=p.stat()
    p.write_bytes(data.replace(str(ancestor).encode(),str(root).encode()))
    os.utime(p,ns=(before.st_atime_ns,before.st_mtime_ns))
for sub,stem,ext in (('iokit','MiniIOMobileFramebuffer','.cpo'),('bsd','kern_exec','.o')):
    d=obj/'DEVELOPMENT_ARM64_PONG'/sub/'DEVELOPMENT'
    m=(d/'Makefile').read_text()
    assert str(ancestor) not in m and str(source) in m, sub
    (d/(stem+ext)).unlink(missing_ok=True)
    (d/(stem+ext+'.json')).unlink(missing_ok=True)
PY
./build-kernel.sh final
"$py" - <<'PY'
from pathlib import Path
import json
root=Path.cwd()
tree=root/'build-tree'
obj=tree/'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
for rel,sub,name in (('iokit/Kernel/MiniIOMobileFramebuffer.cpp','iokit','MiniIOMobileFramebuffer.cpo'),('bsd/kern/kern_exec.c','bsd','kern_exec.o')):
    rec=json.loads((obj/sub/'DEVELOPMENT'/(name+'.json')).read_text().strip().rstrip(','))
    assert Path(rec['file']).resolve()==tree/'.cache/xnu-work'/rel, rec['file']
for f in ('kernel/kernel-ipados18-thor.macho','kernel/mach.development.pong'):
    data=Path(f).read_bytes()
    for marker in json.loads(Path('release-inputs.json').read_bytes())['required_kernel_markers']:
        assert marker.encode() in data, (f,marker)
    assert data.count(Path('runtime/libpong-console-v203.dylib').read_bytes()) == 1, f
    assert Path('runtime/libpong-console-v202.dylib').read_bytes() not in data, f
PY
