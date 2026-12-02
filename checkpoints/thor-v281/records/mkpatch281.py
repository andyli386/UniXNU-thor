"""Reproduce v281's private runtime patch from the v280 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v280.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 280
struct.pack_into("<I", data, 16, 281)
digest = hashlib.sha256(data).hexdigest()
assert digest == "e3bdaa26e2221c5d2e2f5a7990748258b87626c52a278fe281d75219b5f71937"
target = folder / "os-patch-v281.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v280.json").read_text())
record.update(version=281, output="inputs/private/os-patches/os-patch-v281.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
