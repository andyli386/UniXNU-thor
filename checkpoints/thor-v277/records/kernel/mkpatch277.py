#!/usr/bin/env python3
"""mkpatch277.py: the OS patch of v277: that of v276 under 277."""
import hashlib, json, struct, os
from pathlib import Path
import os
D = Path(os.environ.get('THOR_ROOT', '.')) / 'inputs/private/os-patches'
old = (D / 'os-patch-v276.bin').read_bytes()
assert struct.unpack_from('<I', old, 16)[0] == 276
new = bytearray(old); struct.pack_into('<I', new, 16, 277); new = bytes(new)
out = D / 'os-patch-v277.bin'
if not out.exists(): out.write_bytes(new)
record = json.loads((D / 'os-patch-v276.json').read_text())
record.update(version=277, output='inputs/private/os-patches/os-patch-v277.bin', sha256=hashlib.sha256(new).hexdigest())
(D / 'os-patch-v277.json').write_text(json.dumps(record, indent=1) + '\n')
print('os-patch-v277 sha', record['sha256'][:16])
