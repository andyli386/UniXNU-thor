"""Stage the validated diagnostic image in the build's existing console slot."""
from pathlib import Path
import hashlib
import json
import subprocess
import sys
out=Path(__file__).resolve().parent
tree=Path(sys.argv[1]).resolve(strict=True)
work=tree/'.cache/xnu-work'
patch=out/'0002-scope-console-to-ui-diagnostics.patch'
sources=out/'runtime'
image=sources/'libpong-console-v201.dylib'
record=json.loads((sources/'inputs.json').read_text())['payloads'][image.name]
data=image.read_bytes()
if (len(data)!=record['bytes'] or not 0<len(data)<=512*1024 or
    hashlib.sha256(data).hexdigest()!=record['sha256']):
    raise SystemExit('console identity mismatch')
subprocess.run(['/usr/bin/codesign','--verify','--strict',str(image)],check=True)
subprocess.run(['git','apply','--check',str(patch)],cwd=work,check=True)
subprocess.run(['git','apply',str(patch)],cwd=work,check=True)
# The existing kernel writer validates the vnode, writes the bytes and fsyncs
# before publishing readiness. Use a distinct immutable versioned filename.
path=work/'bsd/kern/thor_console_v172_payload.h'
header='#define THOR_CONSOLE_V172_STAGE_PATH "/private/var/thor-console-v201/libpong-console-v201.dylib"\n'
header+='static const unsigned char thor_console_v172_payload[] = {\n'
for offset in range(0,len(data),16):
    header+='    '+','.join(f'0x{b:02x}' for b in data[offset:offset+16])+',\n'
path.write_text(header+'};\n')
print('console bytes',len(data),'sha256',record['sha256'])
