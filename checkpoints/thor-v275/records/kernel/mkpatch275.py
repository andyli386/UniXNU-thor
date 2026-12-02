#!/usr/bin/env python3
"""mkpatch275.py: the OS patch of v275 (inputs/private/os-patches/os-patch-v275.bin and its record): the patch of v274 with its
version number (the u32 at byte 16: 274 to 275; one byte differs).  v274 wrote its 147 records on the phone at its first
boot, so for v275 every record is already new."""
import hashlib, json, struct
from pathlib import Path
import os
D = Path(os.environ.get('THOR_ROOT', '.')) / 'inputs/private/os-patches'
old = (D / 'os-patch-v274.bin').read_bytes()
assert old[:8] == b'THOROSP2' and len(old) == 626688 and struct.unpack_from('<I', old, 16)[0] == 274
new = bytearray(old); struct.pack_into('<I', new, 16, 275); new = bytes(new)
assert sum(a != b for a, b in zip(old, new)) == 1
out = D / 'os-patch-v275.bin'
if out.exists():
    assert out.read_bytes() == new
else:
    out.write_bytes(new)
record = json.loads((D / 'os-patch-v274.json').read_text())
assert record['version'] == 274
record['version'] = 275
record['output'] = 'inputs/private/os-patches/os-patch-v275.bin'
record['sha256'] = hashlib.sha256(new).hexdigest()
(D / 'os-patch-v275.json').write_text(json.dumps(record, indent=1) + '\n')
print('os-patch-v275.bin: %d bytes, sha256 %s' % (len(new), record['sha256']))
