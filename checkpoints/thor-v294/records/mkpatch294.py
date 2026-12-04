"""Reproduce v294's private runtime patch from the v293 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v293.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 293
struct.pack_into("<I", data, 16, 294)
digest = hashlib.sha256(data).hexdigest()
assert digest == "48ad1a350a9de7f28c489e90f8487e2e382431e69c5b13499609bb06a6e4faa4"
target = folder / "os-patch-v294.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v293.json").read_text())
record.update(version=294, output="inputs/private/os-patches/os-patch-v294.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
