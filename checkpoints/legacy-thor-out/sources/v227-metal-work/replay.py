"""Reconstruct v226 and the Weather-compatible frontend and verify both shipped signed binaries."""
import difflib
import hashlib
import json
import runpy
import shutil
import subprocess
import tempfile
from pathlib import Path
w = Path(__file__).resolve().parent
o = w.parent
src_name = "NativeBridgeMetalFrontend.mm"
v226 = o / "v226-unified/prepare/metal"
selection = json.loads((v226 / "selection.json").read_text())
archive = o / "v223-unified/prepare/metal/libpong_metal_bridge.a"
def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
def relink_source(directory, expected, spec):
    make = runpy.run_path(str(o / "v221-unified/prepare/build-metal.py"))["make"]
    obj, dll = make(directory, directory / src_name, archive, True)
    assert digest(directory / src_name) == spec["source_sha256"]
    assert digest(obj) == spec["object_sha256"]
    assert dll.read_bytes() == expected.read_bytes() and digest(dll) == spec["sha256"]
    return dll
assert digest(archive) == selection["archive_sha256"]
old_text = (v226 / "control-source.mm").read_text()
assert old_text.count("texture.surfacePlane=plane") == 1
assert old_text.count("view.surfacePlane=_surfacePlane") == 1
base = w / "baseline"
base.mkdir(exist_ok=True)
(base / src_name).write_text(old_text)
subprocess.run(["patch", "--batch", "--fuzz=0", "-s", "-p1", "-i", str(v226 / "bridge.patch")], cwd=base, check=True)
rel = relink_source(base, o/"v226-unified/runtime/PongMetalBridge.dylib", selection["candidate"])
patch = w / "0001-restore-iosurface-implicit-maintenance.patch"
patch.write_text(''.join(difflib.unified_diff((base/src_name).read_text().splitlines(True), old_text.splitlines(True), 'a/'+src_name, 'b/'+src_name)))
cand = w / "candidate"
cand.mkdir(exist_ok=True)
shutil.copyfile(base / src_name, cand / src_name)
subprocess.run(["patch", "--batch", "--fuzz=0", "-s", "-p1", "-i", str(patch)], cwd=cand, check=True)
dll = relink_source(cand, o/"v225-unified/runtime/PongMetalBridge.dylib", selection["control"])
shutil.copy2(dll, w / dll.name)
metadata = {"parent": selection["candidate"], "candidate": selection["control"], "patch": patch.name,
            "patch_sha256":digest(patch), "archive_sha256": digest(archive)}
(w/"selection.json").write_text(json.dumps(metadata,indent=2)+'\n')
print("Verified v226 and restored v225 signed ARM64 binaries byte-for-byte; v221 IOSurface plane/view fix retained.",flush=True)
