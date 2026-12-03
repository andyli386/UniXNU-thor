"""Reproduce v289's private runtime patch from the v288 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v288.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 288
struct.pack_into("<I", data, 16, 289)
digest = hashlib.sha256(data).hexdigest()
assert digest == "c2f63b4a734d6c88a8d2687ea4e1ebb5c59a6f9e1459c078067966fc1e7faf3b"
target = folder / "os-patch-v289.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v288.json").read_text())
record.update(version=289, output="inputs/private/os-patches/os-patch-v289.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
