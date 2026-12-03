"""Reproduce v286's private runtime patch from the v285 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v285.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 285
struct.pack_into("<I", data, 16, 286)
digest = hashlib.sha256(data).hexdigest()
assert digest == "6eae66c5d70cd78c6c40bfc7cd280d6bbbaab3deb33a92d6d9eca838c2d9a5f5"
target = folder / "os-patch-v286.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v285.json").read_text())
record.update(version=286, output="inputs/private/os-patches/os-patch-v286.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
