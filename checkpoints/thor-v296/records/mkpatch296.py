"""Reproduce v296's private runtime patch from the v295 input."""
import hashlib
import json
import os
import struct
from pathlib import Path

folder = Path(os.environ["THOR_ROOT"]) / "inputs/private/os-patches"
data = bytearray((folder / "os-patch-v295.bin").read_bytes())
assert data[:8] == b"THOROSP2" and struct.unpack_from("<I", data, 16)[0] == 295
struct.pack_into("<I", data, 16, 296)
digest = hashlib.sha256(data).hexdigest()
assert digest == "cdbd400471260c390e61f512305034ab3174acb193c6b7b8aa30f5d40956abae"
target = folder / "os-patch-v296.bin"
if target.exists():
    assert target.read_bytes() == data
else:
    target.write_bytes(data)
record = json.loads((folder / "os-patch-v295.json").read_text())
record.update(version=296, output="inputs/private/os-patches/os-patch-v296.bin", sha256=digest)
metadata = target.with_suffix(".json")
if metadata.exists():
    assert json.loads(metadata.read_text()) == record
else:
    metadata.write_text(json.dumps(record, indent=1) + "\n")
