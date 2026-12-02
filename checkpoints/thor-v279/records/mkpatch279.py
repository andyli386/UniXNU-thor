#!/usr/bin/env python3
"""mkpatch279.py: the OS patch of v279: that of v278 under 279."""
import hashlib, json, struct
from pathlib import Path
import os
D = Path(os.environ.get('THOR_ROOT', '.')) / 'inputs/private/os-patches'
old = (D / 'os-patch-v278.bin').read_bytes()
assert struct.unpack_from('<I', old, 16)[0] == 278
new = bytearray(old); struct.pack_into('<I', new, 16, 279); new = bytes(new)
out = D / 'os-patch-v279.bin'
if not out.exists(): out.write_bytes(new)
r = json.loads((D / 'os-patch-v278.json').read_text())
r.update(version=279, output='inputs/private/os-patches/os-patch-v279.bin', sha256=hashlib.sha256(new).hexdigest())
(D / 'os-patch-v279.json').write_text(json.dumps(r, indent=1) + '\n')
print('os-patch-v279 sha', r['sha256'][:16])
