"""Stage the reviewed Metal bridge with the signed Turnip from v226 in a fresh, content-addressed pool."""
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
base = root.parent / "v226-unified"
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
subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(root / "prepare/metal/replay.py")], check=True, stdout=subprocess.DEVNULL)
turnip_entry = scope["turnip"]
turnip_input = root / "prepare/turnip" / turnip
turnip_spec = {key: turnip_entry[key] for key in ("bytes", "sha256", "uuid")}
turnip_digest = hashlib.sha256(turnip_input.read_bytes()).hexdigest()
assert turnip_entry["name"] == turnip
assert turnip_digest == turnip_spec["sha256"] != baseline["payloads"][turnip]["sha256"]
assert turnip_input.stat().st_size == turnip_spec["bytes"]
assert abi(turnip_input.read_bytes())["uuid"] == turnip_spec["uuid"]
assert abi(turnip_input.read_bytes())["install_name"] == abi((base/"runtime"/turnip).read_bytes())["install_name"]
subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(root/"prepare/turnip/verify-turnip.py")], check=True, stdout=subprocess.DEVNULL)
if action == "stage":
    shutil.copy2(turnip_input, runtime / turnip)
assert (runtime/turnip).read_bytes() == turnip_input.read_bytes()
pair = hashlib.sha256(bytes.fromhex(digest) + bytes.fromhex(turnip_digest)).hexdigest()
pool = "thor-metal-pool-v227-" + pair[:32]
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
    actual["payloads"][turnip] = turnip_spec
    actual["payloads"][bridge] = spec
    inventory.write_text(json.dumps(actual, indent=2) + "\n")
assert (runtime / bridge).read_bytes() == blob and all(file.read_text() == source for file in headers)
assert actual["pool_path"] == "/private/var/" + pool != baseline["pool_path"]
assert actual["payloads"][bridge] == spec and actual["payloads"][turnip] == turnip_spec
print(json.dumps(dict(pool=actual["pool_path"], bridge=digest, uuid=entry["uuid"], turnip=turnip_digest), sort_keys=True))
