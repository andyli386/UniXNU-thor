"""Reproduce v290's private runtime patch from the v289 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v289.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 289
struct.pack_into("<I", data, 16, 290)
digest = hashlib.sha256(data).hexdigest()
assert digest == "a06de10d42c8536b79511d4f0739763cdb39452c5bcfa04b78982fe969e495c7"
target = folder / "os-patch-v290.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v289.json").read_text())
record.update(version=290, output="inputs/private/os-patches/os-patch-v290.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
