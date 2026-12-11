"""Stage the existing v226 diagnostic payload under the v227 boot's private path."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
base = Path(__file__).resolve().parents[2] / "v226-unified"
root = Path(__file__).resolve().parents[1]
scope = json.loads((root/"prepare/scope.json").read_bytes())
args = argparse.ArgumentParser()
args.add_argument("action",choices=["stage","verify"])
mode = args.parse_args().action
wanted = scope.get("collector_path")
if not wanted or scope.get("collector"):
    raise SystemExit(0)
assert not scope.get("collector")
name = "libpong-console-v205.dylib"
old = json.loads((base/"runtime/final-inputs.json").read_bytes())
assert wanted == "/private/var/thor-console-v227/" + name
previous = old["diagnostic_stage_path"]
expected = old["payloads"][name]
blob = (root/"runtime"/name).read_bytes()
assert blob==(base/"runtime"/name).read_bytes() and hashlib.sha256(blob).hexdigest()==expected["sha256"]
subprocess.run(["codesign","--verify","--strict",str(root/"runtime"/name)],check=True)
kern=Path("build-tree/.cache/xnu-work/bsd/kern")
header=kern/"thor_console_v172_payload.h"
text=(base/header).read_text()
assert text.count(previous)==1
text=text.replace(previous,wanted)
source=(root/kern/"kern_exec.c").read_text()
assert previous.rsplit("/",1)[0] not in source and source.count(wanted.split("/")[-2])==2
assert f'thor_stage_ensure_directory(data, "{wanted.split("/")[-2]}"' in source
assert f'thor_stage_data_payload(p, "{wanted.rsplit("/",1)[0]}", THOR_CONSOLE_V172_STAGE_PATH' in source
inventory=root/"runtime/final-inputs.json"
actual=json.loads(inventory.read_bytes())
if mode=="stage":
    (root/header).write_text(text)
    actual["diagnostic_stage_path"]=wanted
    inventory.write_text(json.dumps(actual,indent=2)+"\n")
assert actual["diagnostic_stage_path"]==wanted and actual["payloads"][name]==expected
assert (root/header).read_text()==text
print(json.dumps({"stage_path":wanted,"payload":expected},sort_keys=True))
