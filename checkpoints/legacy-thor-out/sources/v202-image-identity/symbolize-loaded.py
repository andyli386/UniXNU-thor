#!/usr/bin/env python3
"""Resolve recorded renderer stack addresses against the exact local UUID-matched libraries."""
import argparse
import json
import re
import subprocess
from pathlib import Path

IMAGE = re.compile(r'\bIMAGE load=(0x[0-9a-f]+) text_vmaddr=(0x[0-9a-f]+) text_bytes=(0x[0-9a-f]+) uuid=([0-9a-fA-F-]{36}) path=(.*)')
UUID = re.compile(r'UUID:\s+([0-9a-fA-F-]{36})\s+\((arm64e?)\)')
BEGIN = re.compile(r'^BEGIN role=(backboardd|SpringBoard) boot=([\w-]+) pid=(\d+) ')
STACK = re.compile(r'\b(?:pc|lr)=([0-9a-fA-F]+)')
CHAIN = re.compile(r'\bstack=([0-9a-fA-F ]+)')
def identities(lines):
    mapping = {}
    for text in lines:
        m = IMAGE.search(text)
        if not m: continue
        address, vmaddr, size = [int(m[i], 16) for i in (1, 2, 3)]
        binary_id = m[4].upper()
        if address and size:
            mapping[(address, binary_id)] = (address, address + size, vmaddr, binary_id, m[5].strip())
    return list(mapping.values())

def local_libraries(paths):
    selected = {}
    for path in paths:
        output = subprocess.check_output(['xcrun','dwarfdump','--uuid',str(path)],text=True)
        for binary_id, arch in UUID.findall(output):
            selected[binary_id.upper()] = (path,arch)
    return selected

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stack',type=Path,help='one image-stamped or journal-correlated ThorSwipeStack capture')
    parser.add_argument('libraries',type=Path,nargs='+')
    parser.add_argument('--journal',type=Path,help='freeze-evidence.json with boot/role/PID-specific IMAGE records')
    arg=parser.parse_args()
    lines=arg.stack.read_text(errors='replace').splitlines()
    markers=[m for line in lines if (m:=BEGIN.match(line))]
    if len(markers)!=1: parser.error('stack requires a single validated BEGIN')
    role,boot,pid=markers[0].groups()
    records=identities(lines)
    if not records and arg.journal:
        events=json.loads(arg.journal.read_text())['events']
        events=[e for e in events if e.get('boot')==boot and e.get('role')==role and e.get('pid')==int(pid)]
        instances={e.get('instance') for e in events}
        if len(instances)>1: parser.error('multiple journal instances for the same process; cannot assign image map')
        records=identities(e['line'] for e in events)
    libs=local_libraries(arg.libraries)
    if not records: parser.error('no image identities from this stack or its own boot/PID journal')
    mapped={}
    for line in lines:
        if not line.startswith('THREAD '): continue
        addresses=STACK.findall(line)
        chain=CHAIN.search(line)
        if chain: addresses.extend(chain[1].split())
        for raw in addresses:
            pc=int(raw,16)
            # Also accept a signed LR only when its low address uniquely belongs to a recorded range.
            matches=[(image,candidate) for candidate in {pc,pc&0x0000ffffffffffff}
                     for image in records if image[0]<=candidate<image[1]]
            if len(matches)!=1: continue
            image,address=matches[0]
            if image[3] not in libs: continue
            mapped.setdefault((image[0],image[3]),set()).add(address)
    print(f'{role} pid={pid} boot={boot}, recorded images={len(records)}, matching renderer PCs={sum(map(len,mapped.values()))}')
    for (base,binary_id),addresses in sorted(mapped.items()):
        path,arch=libs[binary_id]; addresses=sorted(addresses)
        result=subprocess.check_output(['xcrun','atos','-arch',arch,'-o',str(path),'-l',hex(base)]+list(map(hex,addresses)),text=True)
        for address,symbol in zip(addresses,result.splitlines(),strict=True):
            print(f'{path.name} {binary_id} {address:#x} (+{address-base:#x}) {symbol}')
if __name__=='__main__': main()
