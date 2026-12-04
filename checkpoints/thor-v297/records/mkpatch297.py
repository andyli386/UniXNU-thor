"""Reproduce v297's private runtime patch from the v296 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v296.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 296
struct.pack_into("<I", data, 16, 297)
digest = hashlib.sha256(data).hexdigest()
assert digest == "9888ca2ab632bea7643de1f64c0de9923ca12e69a27b897aee2d766ce6a01197"
target = folder / "os-patch-v297.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v296.json").read_text())
record.update(version=297, output="inputs/private/os-patches/os-patch-v297.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
