"""Reproduce v295's private runtime patch from the v294 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v294.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 294
struct.pack_into("<I", data, 16, 295)
digest = hashlib.sha256(data).hexdigest()
assert digest == "b34d56aafb0e9dcc9246c646af6f033dad1bdc0600f27927c363db67c44295b8"
target = folder / "os-patch-v295.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v294.json").read_text())
record.update(version=295, output="inputs/private/os-patches/os-patch-v295.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
