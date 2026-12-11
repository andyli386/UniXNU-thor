import hashlib
import json
from pathlib import Path
import subprocess
import sys

staging = Path(__file__).resolve().parent
patch = staging / "0001-thor-disable-interaction-mmio-by-default.patch"
expected = json.loads((staging / "display-source-hashes.json").read_text())
work = Path(sys.argv[1]).resolve()
source = work / expected["file"]

def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if sha256(source) != expected["baseline_sha256"] or sha256(patch) != expected["patch_sha256"]:
    raise SystemExit("v170 display patch or XNU baseline hash mismatch")
command = ["git", "-C", str(work), "apply", "--whitespace=error"]
subprocess.run(command + ["--check", str(patch)], check=True)
subprocess.run(command + [str(patch)], check=True)
if sha256(source) != expected["after_sha256"]:
    raise SystemExit("v170 display source hash mismatch after patch")
print("Verified and applied v170 display interaction patch", flush=True)
