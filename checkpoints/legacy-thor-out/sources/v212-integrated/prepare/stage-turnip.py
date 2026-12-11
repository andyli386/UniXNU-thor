"""Embed a signed, hash-identified Turnip together with the original Metal bridge."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess

root = Path(__file__).resolve().parents[1]
base = root.parent/"v211-cpu-demand"
rt = root/"runtime"
name = "libvulkan_freedreno.dylib"
bridge = "PongMetalBridge.dylib"
abi = runpy.run_path(str(base/"package-v211.py"))["v"]["abi"]
args = argparse.ArgumentParser()
args.add_argument("library",type=Path)
args.add_argument("sha256")
args.add_argument("uuid")
a = args.parse_args()
new = a.library.read_bytes()
current = json.loads((base/"runtime/final-inputs.json").read_text())
parent_spec = current["payloads"][name]
digest = hashlib.sha256(new).hexdigest()
assert digest == a.sha256 and digest != parent_spec["sha256"]
spec = abi(new)
before = abi((base/"runtime"/name).read_bytes())
assert spec["install_name"] == before["install_name"]
assert spec["uuid"] == a.uuid and spec["uuid"] != parent_spec["uuid"]
subprocess.run(["codesign","--verify","--strict",a.library],check=True)
bridge_digest = hashlib.sha256((rt/bridge).read_bytes()).hexdigest()
assert bridge_digest == current["payloads"][bridge]["sha256"]
# Both subcomponents participate, so a same-sized library cannot reuse the old on-device stage.
pair = hashlib.sha256(bytes.fromhex(bridge_digest)+bytes.fromhex(digest)).hexdigest()
pool = "thor-metal-pool-v212-"+pair[:32]
h = rt/"thor_metal_pool_payload.h"
source = (base/"runtime"/h.name).read_text().replace(str(base)+"/",str(root)+"/")
assert source.count(Path(current["pool_path"]).name)==1
source = source.replace(Path(current["pool_path"]).name,pool)
source,count = re.subn(r"(?m)^#define THOR_TURNIP_V162_PAYLOAD_BYTES \d+u$",f"#define THOR_TURNIP_V162_PAYLOAD_BYTES {len(new)}u",source)
assert count==1
shutil.copy2(a.library,rt/name)
for dst in (h,root/"build-tree/.cache/xnu-work/bsd/kern"/h.name):
    dst.write_text(source)
current["pool_path"] = "/private/var/"+pool
current["payloads"][name]={"bytes":len(new),"sha256":digest,"uuid":a.uuid}
(rt/"final-inputs.json").write_text(json.dumps(current,indent=2)+"\n")
print(current["pool_path"],a.uuid,digest)
