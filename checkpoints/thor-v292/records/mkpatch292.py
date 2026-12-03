"""Reproduce v292's private runtime patch from the v291 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v291.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 291
struct.pack_into("<I", data, 16, 292)
digest = hashlib.sha256(data).hexdigest()
assert digest == "e17d0f9f42f9ff1d86eeb5069a181761b9b9932a1b0081c473eacd32fcb4d786"
target = folder / "os-patch-v292.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v291.json").read_text())
record.update(version=292, output="inputs/private/os-patches/os-patch-v292.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
