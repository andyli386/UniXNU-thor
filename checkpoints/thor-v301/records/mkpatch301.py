"""Reproduce v301's private runtime patch from the v300 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v300.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 300
struct.pack_into("<I", data, 16, 301)
digest = hashlib.sha256(data).hexdigest()
assert digest == "a3a1cba30d103f3f9752aa74390d5f0a9219c0e9814b87895f6e6f57c63ce8e6"
target = folder / "os-patch-v301.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v300.json").read_text())
record.update(version=301, output="inputs/private/os-patches/os-patch-v301.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
