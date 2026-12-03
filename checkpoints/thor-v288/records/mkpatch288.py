"""Reproduce v288's private runtime patch from the v287 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v287.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 287
struct.pack_into("<I", data, 16, 288)
digest = hashlib.sha256(data).hexdigest()
assert digest == "2206ab2f6572409142023930e8626882de906813dcbf44d311fc56523b6648a4"
target = folder / "os-patch-v288.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v287.json").read_text())
record.update(version=288, output="inputs/private/os-patches/os-patch-v288.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
