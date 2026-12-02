#!/usr/bin/env python3
"""mkpatch278.py: the OS patch of v278: that of v277 under 278."""
import hashlib, json, struct
from pathlib import Path
import os
D = Path(os.environ.get('THOR_ROOT', '.')) / 'inputs/private/os-patches'
old = (D / 'os-patch-v277.bin').read_bytes()
assert struct.unpack_from('<I', old, 16)[0] == 277
new = bytearray(old); struct.pack_into('<I', new, 16, 278); new = bytes(new)
out = D / 'os-patch-v278.bin'
if not out.exists(): out.write_bytes(new)
r = json.loads((D / 'os-patch-v277.json').read_text())
r.update(version=278, output='inputs/private/os-patches/os-patch-v278.bin', sha256=hashlib.sha256(new).hexdigest())
(D / 'os-patch-v278.json').write_text(json.dumps(r, indent=1) + '\n')
print('os-patch-v278 sha', r['sha256'][:16])
