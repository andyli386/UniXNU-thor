"""Force and verify compilation of each changed XNU translation unit."""
import argparse
import json
import hashlib
from pathlib import Path

args = argparse.ArgumentParser()
args.add_argument("action", choices=("force", "check"))
a = args.parse_args()
out = Path(__file__).resolve().parents[1]
tree = out / "build-tree"
work = tree / ".cache/xnu-work"
ancestor = out.parent / "v203-display-120hz/build-tree/.cache/xnu-work"
inputs = json.loads((out / "changes.json").read_bytes())
objects = tree / "build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG"
for rel, entry in inputs["kernel_units"].items():
    path = work / rel
    check_sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    assert check_sha(path) == entry["sha256"] and check_sha(ancestor / rel) == entry["parent_sha256"], rel
    obj = objects / entry["object"]
    cc = Path(str(obj) + ".json")
    make = (obj.parent / "Makefile").read_bytes()
    assert str(work).encode() in make and str(ancestor).encode() not in make
    if a.action == "force":
        cc.unlink(missing_ok=True)
        obj.unlink(missing_ok=True)
    else:
        compile_record = json.loads(cc.read_text().strip().rstrip(","))
        assert Path(compile_record["file"]).resolve() == path and obj.stat().st_size > 0, cc
        print(rel, check_sha(path), "compiled from", compile_record["file"])
for name in ("thor_metal_pool_payload.h", "thor_console_v172_payload.h"):
    assert check_sha(work / "bsd/kern" / name) == inputs["headers"][name]
