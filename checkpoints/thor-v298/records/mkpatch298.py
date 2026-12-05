"""Reproduce v298's private runtime patch from the v297 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v297.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 297
struct.pack_into("<I", data, 16, 298)
digest = hashlib.sha256(data).hexdigest()
assert digest == "33a39276c86b03037141104d04369d1d1788f30019a7274dacda219f405c6e52"
target = folder / "os-patch-v298.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v297.json").read_text())
record.update(version=298, output="inputs/private/os-patches/os-patch-v298.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
