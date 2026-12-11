"""Stage signed v204 components and key each persistent path to its actual contents."""
import argparse
import hashlib
import json
import re
import runpy
import shutil
import subprocess
from pathlib import Path

out = Path(__file__).resolve().parent
parent = out.parent / "v203-display-120hz"
mach = runpy.run_path(str(out.parent / "v200-turnip-ab-candidate/package-v200.py"))["MACHO"]
runtime = out / "runtime"
source = out / "build-tree/.cache/xnu-work/bsd/kern"
args = argparse.ArgumentParser()
args.add_argument("bridge", type=Path)
args.add_argument("bridge_sha")
args.add_argument("console", type=Path)
args.add_argument("console_sha")
v = args.parse_args()
prior = json.loads((parent / "runtime/final-inputs.json").read_bytes())
receipt = json.loads((parent / "runtime/final-inputs.json").read_bytes())
assert (out / "prepare/relocated.ok").is_file()
old_console = Path(prior["diagnostic_stage_path"]).name
new_console = "libpong-console-v204.dylib"
del receipt["payloads"][old_console]
for name, path, digest, install in (
    ("PongMetalBridge.dylib", v.bridge, v.bridge_sha, "@rpath/PongMetalBridge.dylib"),
    (new_console, v.console, v.console_sha, "/pong/" + new_console),
):
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == digest and len(data) > 0, name
    assert mach(data)["install_name"] == install, (name, mach(data))
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(path)], check=True)
    assert digest != prior["payloads"][old_console if name == new_console else name]["sha256"]
    assert mach(data)["uuid"] != prior["payloads"][old_console if name == new_console else name]["uuid"]
    shutil.copy2(path, runtime / name)
    receipt["payloads"][name] = dict(bytes=len(data), sha256=digest, uuid=mach(data)["uuid"])
pool_dir = "thor-metal-pool-v204-" + v.bridge_sha[:16]
receipt["pool_path"] = "/private/var/" + pool_dir
receipt["diagnostic_stage_path"] = "/private/var/thor-console-v204/" + new_console
# Use the existing incbin contract and point it at the isolated build inputs.
header = (parent / "runtime/thor_metal_pool_payload.h").read_text()
header = header.replace(str(parent / "runtime"), str(runtime)).replace(Path(prior["pool_path"]).name, pool_dir)
header, n = re.subn(r"(?m)^#define THOR_METAL_POOL_PAYLOAD_BYTES \d+u$", "#define THOR_METAL_POOL_PAYLOAD_BYTES %du" % receipt["payloads"]["PongMetalBridge.dylib"]["bytes"], header)
assert n == 1 and header.count(str(runtime)) == 2 and str(parent) not in header
assert header.count(pool_dir) == 1
(runtime / "thor_metal_pool_payload.h").write_text(header)
(source / "thor_metal_pool_payload.h").write_text(header)
data = (runtime / new_console).read_bytes()
assert 0 < len(data) < 512 * 1024
lines = ['#define THOR_CONSOLE_V172_STAGE_PATH "' + receipt['diagnostic_stage_path'] + '"',
         'static const unsigned char thor_console_v172_payload[] = {']
for i in range(0,len(data),16):
    lines.append("  " + ",".join(f"0x{byte:02x}" for byte in data[i:i+16]) + ",")
(source / "thor_console_v172_payload.h").write_text("\n".join(lines + ["};", ""]))
ancestor_exec = parent / "build-tree/.cache/xnu-work/bsd/kern/kern_exec.c"
before = ancestor_exec.read_text()
assert before.count("thor-console-v203") == 2 and before.count("THOR CONSOLE V203") == 3
after = before.replace("thor-console-v203", "thor-console-v204").replace("THOR CONSOLE V203", "THOR CONSOLE V204")
assert (source / "kern_exec.c").read_text() in {before, after}
(source / "kern_exec.c").write_text(after)
for name, record in receipt["payloads"].items():
    assert hashlib.sha256((runtime / name).read_bytes()).hexdigest() == record["sha256"]
(runtime / "final-inputs.json").write_text(json.dumps(receipt, indent=2) + "\n")
print(json.dumps(receipt, indent=2))
