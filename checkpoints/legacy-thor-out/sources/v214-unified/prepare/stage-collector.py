"""Install and verify a release-selected diagnostic payload and its active kernel staging path."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import shutil
import tempfile

root = Path(__file__).resolve().parents[1]
base = root.parent / "v213-unified"
prepare = root / "prepare"
scope = json.loads((prepare / "scope.json").read_bytes())
collector = scope.get("collector")
parser = argparse.ArgumentParser()
parser.add_argument("action", choices=["stage", "verify"])
action = parser.parse_args().action
if not collector:
    raise SystemExit(0)
name = "libpong-console-v205.dylib"
assert collector["name"] == name
previous = json.loads((base / "runtime/final-inputs.json").read_bytes())
old_path = previous["diagnostic_stage_path"]
new_path = collector["stage_path"]
assert new_path == "/private/var/thor-console-v214/" + name
assert old_path != new_path
embedded = prepare / "collector" / name
blob = embedded.read_bytes()
sha = hashlib.sha256(blob).hexdigest()
assert sha == collector["sha256"] != previous["payloads"][name]["sha256"]
assert len(blob) == collector["bytes"]
subprocess.run(["codesign", "--verify", "--strict", str(embedded)], check=True)
assert subprocess.check_output(["xcrun", "lipo", "-archs", str(embedded)], text=True).split() == ["arm64"]
assert subprocess.check_output(["xcrun", "otool", "-D", str(embedded)], text=True).splitlines()[-1] == "/pong/" + name
build_info = subprocess.check_output(["xcrun", "vtool", "-show-build", str(embedded)], text=True)
assert "platform IOS" in build_info and "minos 18.0" in build_info
subprocess.run(["xcrun", "dyld_info", "-validate_only", str(embedded)], check=True, stdout=subprocess.DEVNULL)
with tempfile.TemporaryDirectory() as folder:
    recipe = Path(folder) / "runtime"
    contract = json.loads((prepare / "evidence/collector-release.json").read_bytes())
    assert contract["payload_sha256"] == sha and contract["patch_replayed"]
    release_patch = prepare / "evidence/collector-source.patch"
    assert hashlib.sha256(release_patch.read_bytes()).hexdigest() == contract["patch_sha256"]
    baseline_dir = root.parent / "v210-app-stall"
    assert hashlib.sha256((baseline_dir / name).read_bytes()).hexdigest() == previous["payloads"][name]["sha256"]
    recipe.mkdir()
    for filename in contract["sources"]:
        assert Path(filename).name == filename
        if (baseline_dir / filename).is_file():
            shutil.copy2(baseline_dir / filename, recipe / filename)
    subprocess.run(["git", "apply", "--check", str(release_patch)], cwd=recipe, check=True)
    subprocess.run(["git", "apply", str(release_patch)], cwd=recipe, check=True)
    for filename, expected in contract["sources"].items():
        assert hashlib.sha256((recipe / filename).read_bytes()).hexdigest() == expected
        assert (recipe / filename).read_bytes() == (prepare / "collector" / filename).read_bytes()
    subprocess.run(["/bin/bash", str(recipe / "build-capture.sh")], check=True, cwd=recipe,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert (recipe / name).read_bytes() == blob
uuid = subprocess.check_output(["xcrun", "dwarfdump", "--uuid", str(embedded)], text=True).split()[1]
assert uuid == collector["uuid"] != previous["payloads"][name]["uuid"]
runtime = root / "runtime"
kern = root / "build-tree/.cache/xnu-work/bsd/kern"
header = kern / "thor_console_v172_payload.h"
source = (kern / "kern_exec.c").read_text()
guard = "THOR_CONSOLE_V172_STAGE_PATH"
assert old_path.rsplit("/", 1)[0] not in source and source.count(new_path.split("/")[-2]) == 2
assert f'thor_stage_ensure_directory(data, "{new_path.split("/")[-2]}"' in source
assert f'thor_stage_data_payload(p, "{new_path.rsplit("/",1)[0]}", {guard}' in source
assert f"static const char library[] = {guard};" in source
assert "thor_console_v172_payload, sizeof(thor_console_v172_payload), true" in source
wanted = previous.copy()
wanted["payloads"] = dict(previous["payloads"])
wanted["payloads"][name] = dict(sha256=sha, uuid=uuid, bytes=len(blob))
wanted["diagnostic_stage_path"] = new_path
if action == "stage":
    lines = [f'#define {guard} "{new_path}"', "static const unsigned char thor_console_v172_payload[] = {"]
    for off in range(0, len(blob), 16):
        lines.append("  " + "".join(f"0x{x:02x}," for x in blob[off:off + 16]))
    header.write_text("\n".join(lines) + "\n};\n")
    (runtime / name).write_bytes(blob)
    (runtime / "final-inputs.json").write_text(json.dumps(wanted, indent=2) + "\n")
text = header.read_text()
prefix = f'#define {guard} "{new_path}"\nstatic const unsigned char thor_console_v172_payload[] = {{\n'
assert text.startswith(prefix) and text.endswith("};\n")
assert bytes(int(n, 16) for n in re.findall(r"0x([0-9a-f]{2}),", text[len(prefix):-3])) == blob
inventory = json.loads((runtime / "final-inputs.json").read_bytes())
assert (runtime / name).read_bytes() == blob
assert inventory["payloads"][name] == wanted["payloads"][name] and inventory["diagnostic_stage_path"] == new_path
print(json.dumps(dict(name=name, sha256=sha, uuid=uuid, bytes=len(blob), stage_path=new_path), sort_keys=True))
