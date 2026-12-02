"""Reproduce v282's private runtime patch from the v281 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v281.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 281
struct.pack_into("<I", data, 16, 282)
digest = hashlib.sha256(data).hexdigest()
assert digest == "99a69038e99da4ead7df64802389df5cd94c966d140b5b07aa0a868b5bacb59d"
target = folder / "os-patch-v282.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v281.json").read_text())
record.update(version=282, output="inputs/private/os-patches/os-patch-v282.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
