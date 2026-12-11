import hashlib
import json
import subprocess
import sys
from pathlib import Path

out = Path(__file__).resolve().parent.parent
previous = out.parent / "v177-frame-aoss"
source = out.parent.parent / "thor-v178-commits" / "PongAdreno"
patches = out / "v178-patches"
device = out / "device" / "drivers" / "PongAdreno"
old_device = previous / "device" / "drivers" / "PongAdreno"

def git(*args):
    return subprocess.check_output(["git", "-C", str(source), *args])

base = git("rev-parse", "c209a8a^{commit}").decode().strip()
commit = git("rev-parse", sys.argv[1] + "^{commit}").decode().strip()
subprocess.run(["git", "-C", str(source), "merge-base", "--is-ancestor", base, commit], check=True)
changes = git("diff", "--no-renames", "--name-status", "-z", base, commit).decode().strip("\0").split("\0")
if len(changes) < 2 or len(changes) % 2:
    raise SystemExit("No complete committed Adreno changes to stage")
file_data = {}
for status, relative in zip(changes[::2], changes[1::2]):
    if status not in {"A", "M"}:
        raise SystemExit(f"Unexpected tracked file operation {status}: {relative}")
    path = device / relative
    baseline = old_device / relative
    if path.resolve() != path or not path.is_relative_to(device):
        raise SystemExit(f"Unsafe Adreno source target: {path}")
    if status == "M":
        base_source = git("show", f"{base}:{relative}")
        if baseline.read_bytes() != base_source or path.read_bytes() != base_source:
            raise SystemExit(f"Baseline driver source mismatch for {relative}")
    elif path.exists() or baseline.exists():
        raise SystemExit(f"New file already exists in a build input: {relative}")
    file_data[path] = git("show", f"{commit}:{relative}")

result = {}
for path, payload in file_data.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".v178-new")
    tmp.write_bytes(payload)
    if path.exists():
        tmp.chmod(path.stat().st_mode & 0o777)
    tmp.replace(path)
    result[str(path.relative_to(out / "device"))] = hashlib.sha256(payload).hexdigest()
(patches / "device.json").write_text(json.dumps(result, indent=2) + "\n")
(patches / "adreno-provenance.json").write_text(json.dumps({"base": base, "commit": commit}, indent=2) + "\n")
(patches / "PongAdreno.patch").write_bytes(git("format-patch", "--stdout", f"{base}..{commit}"))
for path, sha in result.items():
    print(f"{sha}  {path}")
print(f"Integrated PongAdreno {commit}")
