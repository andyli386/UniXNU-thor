#!/usr/bin/env python3
"""mkpatch280.py: the OS patch of v280: v279's under 280."""
import hashlib, json, struct, os
from pathlib import Path
D = Path(os.environ.get('THOR_ROOT', '/Users/stelax/projects/thor')) / 'inputs/private/os-patches'
old = (D / 'os-patch-v279.bin').read_bytes()
assert struct.unpack_from('<I', old, 16)[0] == 279
new = bytearray(old); struct.pack_into('<I', new, 16, 280); new = bytes(new)
out = D / 'os-patch-v280.bin'
if not out.exists(): out.write_bytes(new)
r = json.loads((D / 'os-patch-v279.json').read_text())
r.update(version=280, output='inputs/private/os-patches/os-patch-v280.bin', sha256=hashlib.sha256(new).hexdigest())
(D / 'os-patch-v280.json').write_text(json.dumps(r, indent=1) + '\n')
print('os-patch-v280 sha', r['sha256'][:16])
