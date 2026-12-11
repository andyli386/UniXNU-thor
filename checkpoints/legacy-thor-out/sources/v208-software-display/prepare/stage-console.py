"""Stage a signed collector with its own Data path and preserve every other payload."""
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
old = root.parent / 'v207-software-display'
name = 'libpong-console-v205.dylib'
input_path, digest, uid = sys.argv[1:]
binary = Path(input_path).read_bytes()
macho = runpy.run_path(str(root.parent/'v200-turnip-ab-candidate/package-v200.py'))['MACHO'](binary)
assert hashlib.sha256(binary).hexdigest() == digest and 0<len(binary)<512*1024
assert macho['uuid'] == uid and macho['install_name'] == '/pong/'+name
subprocess.run(['codesign','--verify','--strict',input_path],check=True)
prior = json.loads((old/'runtime/final-inputs.json').read_text())
assert prior['payloads'][name]['sha256'] != digest
newpath='/private/var/thor-console-v208/'+name
prior['payloads'][name]={'sha256':digest,'bytes':len(binary),'uuid':uid}
prior['diagnostic_stage_path']=newpath
kern=root/'build-tree/.cache/xnu-work/bsd/kern'
orig=kern/'kern_exec.c'
text=orig.read_text()
assert text.count('thor-console-v205')==2
orig.write_text(text.replace('thor-console-v205','thor-console-v208'))
header=['#define THOR_CONSOLE_V172_STAGE_PATH "'+newpath+'"','static const unsigned char thor_console_v172_payload[] = {']
for i in range(0,len(binary),16):
    header.append('  '+','.join(f'0x{x:02x}' for x in binary[i:i+16])+',')
(kern/'thor_console_v172_payload.h').write_text('\n'.join(header+['};','']))
shutil.copy2(input_path,root/'runtime'/name)
(root/'runtime/final-inputs.json').write_text(json.dumps(prior,indent=2)+'\n')
