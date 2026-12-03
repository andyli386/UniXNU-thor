"""Reproduce v291's private runtime patch from the v290 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v290.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 290
struct.pack_into("<I", data, 16, 291)
digest = hashlib.sha256(data).hexdigest()
assert digest == "9f00d0bc18376b6b30c368a2f898d9aa3fc163d89942470ee83c17e9de7a5a2d"
target = folder / "os-patch-v291.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v290.json").read_text())
record.update(version=291, output="inputs/private/os-patches/os-patch-v291.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
