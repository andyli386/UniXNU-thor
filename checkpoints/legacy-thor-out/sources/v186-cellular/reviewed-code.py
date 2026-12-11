import hashlib
import json
from pathlib import Path
import re
import subprocess

out = Path(__file__).resolve().parent
def run(args):
    return subprocess.check_output(args, text=True)

def assembly(path, symbol, relocate=False):
    args=['xcrun','llvm-objdump', '-dr' if relocate else '-d', '--disassemble-symbols='+symbol,str(path)]
    return run(args)

def touch_branches(path):
    asm=assembly(path,'_fts_dispatch')
    flow=[]
    base=None
    for line in asm.splitlines():
        if match := re.match(r'\s*([0-9a-f]+) <_fts_dispatch>:', line):
            base=int(match[1],16)
        elif match := re.match(r'\s*([0-9a-f]+):\s+[0-9a-f]+\s+(b\.\w+|cbnz|cbz|tbz|tbnz)\s+.*<_fts_dispatch(?:\+0x([0-9a-f]+))?>',line):
            if base is None: raise ValueError(path)
            flow.append((int(match[1],16)-base,match[2],int(match[3] or '0',16)))
    if len(flow)<12: raise ValueError(f'Could not identify touch branches in {path}: {len(flow)}')
    return flow

if __name__=='__main__':
    obj=out/'build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/pong_fts.o'
    final_touch=touch_branches(out.parent/'v186-touch-staging/pong_fts.o')
    if touch_branches(out/'intermediate-build-inputs/pong_fts.o')==final_touch:
        raise ValueError('Unreviewed dispatcher matches final branch pattern')
    assert touch_branches(obj)==final_touch
    target='__ZN12_GLOBAL__N_121modemFirmwareTransferERNS_18ModemFirmwareProbeERNS_23ModemFirmwareLoadCountsEPFbPvyPKhjES4_'
    directory=out/'build-tree/build/native-ufs'
    ufs=directory/'PongUfsTransport.o'
    def time_calls(path):
        obj=path.suffix=='.o'
        asm=assembly(path,target,obj)
        matches=[line for line in asm.splitlines() if (
             'ARM64_RELOC_BRANCH26' in line and line.split()[-1]=='_mach_absolute_time'
             if obj else re.search(r'\bbl\s+.*<_mach_absolute_time>',line))]
        return len(matches)
    if time_calls(out/'intermediate-build-inputs/PongUfsTransport.o')!=1: raise ValueError('Unexpected first UFS object')
    assert time_calls(ufs)==2
    member=subprocess.check_output(['xcrun','ar','-p',str(directory/'libNativeUfs.a'),'PongUfsTransport.o'])
    assert member==ufs.read_bytes()
    for name in ('mach.development.pong','kernel-ipados18-thor.macho'):
        path=out/'kernel'/name
        assert time_calls(path)==2,path
        assert touch_branches(path)==final_touch,path
    receipt={'ufs_deadline_calls':2,'touch_conditional_branches':len(final_touch),
             'touch_branch_map_sha256':hashlib.sha256(json.dumps(final_touch).encode()).hexdigest(),
             'ufs_verified_archive_member_sha256':hashlib.sha256(member).hexdigest()}
    (out/'reviewed-code.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print('Final ARM64 UFS timeout and touch FIFO generation checks matched in fresh objects and both linked kernels.')
