"""Reproduce v293's private runtime patch from the v292 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v292.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 292
struct.pack_into("<I", data, 16, 293)
digest = hashlib.sha256(data).hexdigest()
assert digest == "91d59f510135f7fd825f17e7080375c8172bcf3b80d2ee85394cd25bcf4250e6"
target = folder / "os-patch-v293.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v292.json").read_text())
record.update(version=293, output="inputs/private/os-patches/os-patch-v293.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
