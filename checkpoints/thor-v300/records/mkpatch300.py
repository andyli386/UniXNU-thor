"""Reproduce v300's private runtime patch from the v299 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v299.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 299
struct.pack_into("<I", data, 16, 300)
digest = hashlib.sha256(data).hexdigest()
assert digest == "0de547f88a49e4fe87e7e9f2ec240490c8b0be1629fc49fd5c11ec26eeef202e"
target = folder / "os-patch-v300.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v299.json").read_text())
record.update(version=300, output="inputs/private/os-patches/os-patch-v300.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
