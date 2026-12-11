import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess

out=Path(__file__).resolve().parent
old=out.parent/'v186-cellular'
audit=runpy.run_path(str(old/'reviewed-code.py'))
def run(args):
    return subprocess.check_output(args)
def digest(data):
    return hashlib.sha256(data).hexdigest()
def path_hash(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def count_calls(path):
    name='__ZN12_GLOBAL__N_121modemFirmwareTransferERNS_18ModemFirmwareProbeERNS_23ModemFirmwareLoadCountsEPFbPvyPKhjES4_'
    reloc=path.suffix=='.o'
    asm=audit['assembly'](path,name,reloc)
    return sum(1 for ln in asm.splitlines() if (
        'ARM64_RELOC_BRANCH26' in ln and ln.split()[-1]=='_mach_absolute_time'
        if reloc else re.search(r'\bbl\s+.*<_mach_absolute_time>',ln)))
def arch_member(dirpath,archive,obj):
    objpath=dirpath/obj
    member=run(['xcrun','ar','-p',str(dirpath/archive),obj])
    if member != objpath.read_bytes():
        raise ValueError(f'Archive does not contain the assembled input {objpath}')
    return digest(member)

kernels=[out/'kernel'/name for name in ('mach.development.pong','kernel-ipados18-thor.macho')]
receipt={}
old_release=json.loads((old/'release-v186.json').read_text())
if path_hash(old/old_release['image'])!=old_release['image_sha256']:
    raise ValueError('v186 reference failed image verification')
objroot=out/'build-tree/build'
for d,name,archive in [('pong-power','PongPlatformResources.o','libPongPower.a'),('native-ufs','PongUfsTransport.o','libNativeUfs.a')]:
    receipt[d+'_archive_member_sha256']=arch_member(objroot/d,archive,name)
# Validate the two retained v186 fixes against its published machine-code result.
old_touch='build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/pong_fts.o'
if path_hash(old/'build-tree/.cache/xnu-work/bsd/dev/pong_fts.c')==path_hash(out/'build-tree/.cache/xnu-work/bsd/dev/pong_fts.c'):
    ref=old_release['reviewed_machine_code']['touch_branch_map_sha256']
    for target in [out/old_touch]+kernels:
        expected_fingerprint=digest(json.dumps(audit['touch_branches'](target)).encode())
        if expected_fingerprint!=ref:raise ValueError(f'Final v186 touch logic changed in {target}')
    receipt['retained_touch_branch_sha256']=ref
for path in [objroot/'native-ufs/PongUfsTransport.o']+kernels:
    if count_calls(path)!=old_release['reviewed_machine_code']['ufs_deadline_calls']:
        raise ValueError(f'Final UFS deadline receipt differs: {path}')
receipt['retained_ufs_deadline_calls']=old_release['reviewed_machine_code']['ufs_deadline_calls']
requested=out/'v187-patches/required-callers.json'
if requested.exists():
    required=json.loads(requested.read_text())
    for member,symbols in required.items():
        objpath=out/member
        target=run(['xcrun','llvm-objdump','-r',str(objpath)]).decode()
        for symbol in symbols:
            if not any(ll.split()[-2:]==['ARM64_RELOC_BRANCH26',symbol] for ll in target.splitlines()):
                raise ValueError(f'Missing call from {member} to {symbol}')
    receipt['required_calls']=required
display=out/'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo'
initial=out/'first-compiled-inputs/MiniIOMobileFramebuffer.cpo'
if display.stat().st_mtime_ns <= (initial.parent/'first-kernel.ready').stat().st_mtime_ns or path_hash(initial)==path_hash(display):
    raise ValueError('Updated display probe did not produce a fresh, distinct object')
for marker in (b'idle-software',b'no-new-write',b'power-raced'):
    if marker not in display.read_bytes() or marker in initial.read_bytes():
        raise ValueError(f'Unexpected old or final probe marker {marker!r}')
receipt['display_review']={'first_probe_object':path_hash(initial),'idle_gated_probe_object':path_hash(display)}
receipt['new_runtime_paths']=runpy.run_path(str(out/'audit-new-paths.py'),run_name='__main__')['checks']
(out/'reviewed-code.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
print('Verified component archive membership, retained v186 machine code and v187 call graph.')
