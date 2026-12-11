#!/usr/bin/env python3
"""Place the new diagnostic build in the established v201 component slot."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
import runpy

out = Path(__file__).resolve().parent
parent = out.parent / 'v202-swipe-recovery'
source = out / 'build-tree/.cache/xnu-work/bsd/kern'
tools = runpy.run_path(str(out.parent / 'v200-turnip-ab-candidate/package-v200.py'))
p = argparse.ArgumentParser()
p.add_argument('component',type=Path)
p.add_argument('sha256')
a = p.parse_args()
name = 'libpong-console-v203.dylib'
data = a.component.read_bytes()
digest = hashlib.sha256(data).hexdigest()
if digest != a.sha256 or not 0 < len(data) <= 512*1024:
    raise SystemExit('diagnostic digest or size mismatch')
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(a.component)],check=True)
info = tools['MACHO'](data)
if info.get('install_name') != '/pong/'+name:
    raise SystemExit('unexpected diagnostic install name')
before = json.loads((parent/'runtime/final-inputs.json').read_bytes())
old_name = 'libpong-console-v202.dylib'
if info['uuid'] == before['payloads'][old_name]['uuid']:
    raise SystemExit('unexpected previous diagnostic')
receipt = {'pool_path':before['pool_path'],
           'payloads':{k:v for k,v in before['payloads'].items() if k!=old_name},
           'diagnostic_stage_path':'/private/var/thor-console-v203/'+name}
receipt['payloads'][name] = {'bytes':len(data),'sha256':digest,'uuid':info['uuid']}
for k,v in receipt['payloads'].items():
    if k==name:continue
    if tools['sha_file'](out/'runtime'/k)!=v['sha256']:
        raise SystemExit('changed preexisting runtime '+k)
shutil.copy2(a.component,out/'runtime'/name)
proc = source/'kern_exec.c'
baseline = parent/'build-tree/.cache/xnu-work/bsd/kern/kern_exec.c'
prior = baseline.read_text()
if prior.count('thor-console-v202')!=2 or prior.count('THOR CONSOLE V202')!=3:
    raise SystemExit('unexpected producer source')
expected=prior.replace('thor-console-v202','thor-console-v203').replace('THOR CONSOLE V202','THOR CONSOLE V203')
if proc.read_text() not in (prior,expected):
    raise SystemExit('unaccounted producer source changes')
proc.write_text(expected)
header = '#define THOR_CONSOLE_V172_STAGE_PATH "'+receipt['diagnostic_stage_path']+'"\n'
header += 'static const unsigned char thor_console_v172_payload[] = {\n'
for i in range(0,len(data),16):
    header += '  '+','.join(f'0x{b:02x}' for b in data[i:i+16])+',\n'
(source/'thor_console_v172_payload.h').write_text(header+'};\n')
(out/'runtime/final-inputs.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(name,digest,info['uuid'])
