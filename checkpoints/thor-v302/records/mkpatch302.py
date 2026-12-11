"""Reproduce v302's private runtime patch from the v301 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v301.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 301
struct.pack_into("<I", data, 16, 302)
digest = hashlib.sha256(data).hexdigest()
assert digest == "a31483e43bdf051a7c11d41e2e437b929f7796fa95fa7932aa3682d3a5ba46ad"
target = folder / "os-patch-v302.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v301.json").read_text())
record.update(version=302, output="inputs/private/os-patches/os-patch-v302.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
