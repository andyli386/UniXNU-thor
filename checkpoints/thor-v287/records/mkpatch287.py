"""Reproduce v287's private runtime patch from the v286 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v286.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 286
struct.pack_into("<I", data, 16, 287)
digest = hashlib.sha256(data).hexdigest()
assert digest == "06334d422c4069fc3891ffc0c02c922288460bb8bffaf3a8e09e4d8ca621e860"
target = folder / "os-patch-v287.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v286.json").read_text())
record.update(version=287, output="inputs/private/os-patches/os-patch-v287.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
