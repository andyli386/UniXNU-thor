"""Reproduce v285's private runtime patch from the v284 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v284.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 284
struct.pack_into("<I", data, 16, 285)
digest = hashlib.sha256(data).hexdigest()
assert digest == "d84ceaed10d320516afd9a92f2e6a3bbda215c4ee30fe1932a82ef0f79b445e3"
target = folder / "os-patch-v285.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v284.json").read_text())
record.update(version=285, output="inputs/private/os-patches/os-patch-v285.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
