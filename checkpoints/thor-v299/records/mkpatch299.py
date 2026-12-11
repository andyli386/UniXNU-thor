"""Reproduce v299's private runtime patch from the v298 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v298.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 298
struct.pack_into("<I", data, 16, 299)
digest = hashlib.sha256(data).hexdigest()
assert digest == "8fdc697a88bbeb0ed1fc940624728d18382d115af100ff097fd84e66887740ba"
target = folder / "os-patch-v299.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v298.json").read_text())
record.update(version=299, output="inputs/private/os-patches/os-patch-v299.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
