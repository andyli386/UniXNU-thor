"""Stage the reviewed Metal bridge with the signed Turnip from v213 in a fresh, content-addressed pool."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import runpy
import subprocess
import shutil
import tempfile

root = Path(__file__).resolve().parents[1]
base = root.parent / "v213-unified"
scope = json.loads((root / "prepare/scope.json").read_bytes())
parser = argparse.ArgumentParser()
parser.add_argument("action", choices=["stage", "verify"])
action = parser.parse_args().action
entry = scope.get("metal")
if not entry:
    raise SystemExit(0)
bridge = "PongMetalBridge.dylib"
turnip = "libvulkan_freedreno.dylib"
abi = runpy.run_path(str(root.parent / "v211-cpu-demand/package-v211.py"))["v"]["abi"]
input_file = root / "prepare/metal" / bridge
runtime = root / "runtime"
baseline = json.loads((base / "runtime/final-inputs.json").read_bytes())
blob = input_file.read_bytes()
digest = hashlib.sha256(blob).hexdigest()
assert entry["name"] == bridge and digest == entry["sha256"] != baseline["payloads"][bridge]["sha256"]
assert entry["bytes"] == len(blob) and entry["uuid"] == abi(blob)["uuid"] != baseline["payloads"][bridge]["uuid"]
assert abi(blob)["install_name"] == abi((base / "runtime" / bridge).read_bytes())["install_name"]
subprocess.run(["codesign", "--verify", "--strict", str(input_file)], check=True)
subprocess.run(["xcrun", "dyld_info", "-validate_only", str(input_file)], check=True, stdout=subprocess.DEVNULL)
assert subprocess.check_output(["xcrun", "lipo", "-archs", str(input_file)], text=True).split() == ["arm64"]
work = root / "prepare/metal"
report = json.loads((work / "build.json").read_bytes())
assert report["baseline_sha256"] == baseline["payloads"][bridge]["sha256"] and report["candidate_sha256"] == digest
assert report["candidate_uuid"] == entry["uuid"] and report["control_code_and_constants_equal"]
with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
    recipe = Path(tmp) / "metal"
    recipe.mkdir()
    src_name = "NativeBridgeMetalFrontend.mm"
    old = root.parent / "v206-metal-analysis/candidate" / src_name
    assert hashlib.sha256(old.read_bytes()).hexdigest() == report["baseline_source_sha256"]
    shutil.copy2(old, recipe / src_name)
    patch = work / "0001-register-handler-dependencies-before-native-waits.patch"
    subprocess.run(["git", "apply", "--check", str(patch)], cwd=recipe, check=True)
    subprocess.run(["git", "apply", str(patch)], cwd=recipe, check=True)
    assert (recipe / src_name).read_bytes() == (work / src_name).read_bytes()
    assert hashlib.sha256((recipe / src_name).read_bytes()).hexdigest() == report["candidate_source_sha256"]
    if action == "stage":
        shutil.copy2(work / "build.py", recipe / "build.py")
        subprocess.run(["python3.13", "-IB", str(recipe / "build.py")], check=True, stdout=subprocess.DEVNULL)
        assert (recipe / src_name).read_bytes() == (work / src_name).read_bytes()
        assert (recipe / "candidate.o").read_bytes() == (work / "candidate.o").read_bytes()
        assert (recipe / bridge).read_bytes() == blob
turnip_digest = hashlib.sha256((runtime / turnip).read_bytes()).hexdigest()
assert turnip_digest == baseline["payloads"][turnip]["sha256"]
pair = hashlib.sha256(bytes.fromhex(digest) + bytes.fromhex(turnip_digest)).hexdigest()
pool = "thor-metal-pool-v214-" + pair[:32]
header_name = "thor_metal_pool_payload.h"
source = (base / "runtime" / header_name).read_text().replace(str(base) + "/", str(root) + "/")
assert source.count(Path(baseline["pool_path"]).name) == 1
source = source.replace(Path(baseline["pool_path"]).name, pool)
source, count = re.subn(r"(?m)^#define THOR_METAL_POOL_PAYLOAD_BYTES \d+u$", f"#define THOR_METAL_POOL_PAYLOAD_BYTES {len(blob)}u", source)
assert count == 1
assert f'#define THOR_TURNIP_V162_PAYLOAD_BYTES {(runtime/turnip).stat().st_size}u' in source
headers = [runtime / header_name, root / "build-tree/.cache/xnu-work/bsd/kern" / header_name]
inventory = runtime / "final-inputs.json"
actual = json.loads(inventory.read_bytes())
spec = dict(bytes=len(blob), sha256=digest, uuid=entry["uuid"])
if action == "stage":
    (runtime / bridge).write_bytes(blob)
    for file in headers:
        file.write_text(source)
    actual["pool_path"] = "/private/var/" + pool
    actual["payloads"][bridge] = spec
    inventory.write_text(json.dumps(actual, indent=2) + "\n")
assert (runtime / bridge).read_bytes() == blob and all(file.read_text() == source for file in headers)
assert actual["pool_path"] == "/private/var/" + pool != baseline["pool_path"]
assert actual["payloads"][bridge] == spec and actual["payloads"][turnip] == baseline["payloads"][turnip]
print(json.dumps(dict(pool=actual["pool_path"], bridge=digest, uuid=entry["uuid"], turnip=turnip_digest), sort_keys=True))
