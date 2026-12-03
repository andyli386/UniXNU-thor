"""Reproduce v284's private runtime patch from the v283 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v283.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 283
struct.pack_into("<I", data, 16, 284)
digest = hashlib.sha256(data).hexdigest()
assert digest == "692242d572519a755b33e90389d8541af501fac82434d09ae7b411786a281e8d"
target = folder / "os-patch-v284.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v283.json").read_text())
record.update(version=284, output="inputs/private/os-patches/os-patch-v284.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
