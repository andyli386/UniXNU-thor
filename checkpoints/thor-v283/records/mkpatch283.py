"""Reproduce v283's private runtime patch from the v282 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v282.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 282
struct.pack_into("<I", data, 16, 283)
digest = hashlib.sha256(data).hexdigest()
assert digest == "70a3e5d8208b2cf9446ec2817d8229bbb5cbc29f0c3596099efb49ad0b563f88"
target = folder / "os-patch-v283.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v282.json").read_text())
record.update(version=283, output="inputs/private/os-patches/os-patch-v283.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
