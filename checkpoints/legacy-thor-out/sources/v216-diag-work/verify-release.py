from pathlib import Path
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parent
parent = root.parent / "v214-unified/prepare/collector"
baseline_runtime = root.parent / "v215-unified/runtime"
candidate = root / "candidate"
name = "libpong-console-v205.dylib"
patch = root / "collector-source.patch"
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def out(*cmd):
    return subprocess.check_output(cmd, text=True).strip()
assert (parent / name).read_bytes() == (baseline_runtime / name).read_bytes()
src = sorted(p.name for p in candidate.iterdir() if p.suffix in (".c", ".h", ".sh"))
old = {p.name for p in parent.iterdir() if p.suffix in (".c", ".h", ".sh")}
assert old <= set(src)
parts = []
for file in src:
    before, after = parent/file, candidate/file
    parts.extend(difflib.unified_diff(before.read_text().splitlines(True) if before.is_file() else [], after.read_text().splitlines(True), 'a/'+file if before.is_file() else '/dev/null', 'b/'+file))
patch.write_text(''.join(parts))
with tempfile.TemporaryDirectory() as d:
    tmp = Path(d) / "diag"
    tmp.mkdir()
    for file in old:
        shutil.copy2(parent/file, tmp/file)
    subprocess.run(["git","apply","--check",str(patch)],cwd=tmp,check=True)
    subprocess.run(["git","apply",str(patch)],cwd=tmp,check=True)
    for file in src:
        assert (tmp/file).read_bytes()==(candidate/file).read_bytes(),file
    subprocess.run(["/bin/bash","build-capture.sh"],cwd=tmp,check=True)
    assert (tmp/name).read_bytes()==(candidate/name).read_bytes()
assert 'thor-edge-main stage=queue-delayed' in (candidate/name).read_bytes().decode('latin1')
assert b'edge_probe=v216' in (candidate/name).read_bytes() and b'edge_probe=v216' not in (parent/name).read_bytes()
assert out("xcrun","lipo","-archs",str(candidate/name)) == "arm64"
assert out("xcrun","otool","-D",str(candidate/name)).splitlines()[-1] == "/pong/"+name
assert 'platform IOS' in out("xcrun","vtool","-show-build",str(candidate/name))
assert 'minos 18.0' in out("xcrun","vtool","-show-build",str(candidate/name))
identity=out("xcrun","dwarfdump","--uuid",str(candidate/name)).split()[1]
old_identity=out("xcrun","dwarfdump","--uuid",str(parent/name)).split()[1]
assert identity != old_identity
contract=dict(name=name,stage_path="/private/var/thor-console-v216/"+name,bytes=(candidate/name).stat().st_size,uuid=identity,payload_sha256=sha(candidate/name),sha256=sha(candidate/name),patch_replayed=True,patch_sha256=sha(patch),sources={file:sha(candidate/file) for file in src},baseline_sources={file:sha(parent/file) for file in sorted(old)},baseline_payload_sha256=sha(parent/name),baseline_uuid=old_identity,source_reference="v214-unified/prepare/collector",purpose="Observe delayed main-queue acknowledgements following bottom-edge releases on the active foreground app")
(root/"collector-release.json").write_text(json.dumps(contract,indent=2)+"\n")
print(identity, contract['bytes'], contract['sha256'], contract['patch_sha256'],flush=True)
