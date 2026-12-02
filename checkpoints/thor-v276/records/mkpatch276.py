#!/usr/bin/env python3
"""mkpatch276.py: the OS patch of v276: that of v275 with its version number (274->276: the u32 at byte 16)."""
import hashlib, json, struct
from pathlib import Path
import os
D = Path(os.environ.get('THOR_ROOT', '.')) / 'inputs/private/os-patches'
old = (D / 'os-patch-v275.bin').read_bytes()
assert struct.unpack_from('<I', old, 16)[0] == 275
new = bytearray(old); struct.pack_into('<I', new, 16, 276); new = bytes(new)
out = D / 'os-patch-v276.bin'
if not out.exists(): out.write_bytes(new)
record = json.loads((D / 'os-patch-v275.json').read_text())
record.update(version=276, output='inputs/private/os-patches/os-patch-v276.bin', sha256=hashlib.sha256(new).hexdigest())
(D / 'os-patch-v276.json').write_text(json.dumps(record, indent=1) + '\n')
print('os-patch-v276.bin sha', record['sha256'][:16])
