"""Integrate the LTO artifact and independently recompile and relink the selected Metal sources."""
from pathlib import Path
import hashlib,json,shutil,subprocess
work=Path(__file__).resolve().parent
out=work.parent
r=out/"v221-unified"
p=r/"prepare"
ev=p/"evidence"
recipe=p/"metal"
w=out/"v221-cadence-work"
def sha(f):
    with f.open("rb") as fp:return hashlib.file_digest(fp,"sha256").hexdigest()
meta=json.loads((w/"build.json").read_bytes())
snap=json.loads((ev/"combined-rust-inputs.json").read_bytes())
patch=Path(meta["patch"])
archive=Path(meta["archive"])
assert meta["source_replay"]=="pass" and meta["arm64_release"]["exit_code"]==0
assert sha(archive)==meta["archive_sha256"] and sha(patch)==meta["patch_sha256"]
assert meta["baseline_archive_sha256"]=="bb06c8781d89cd29497098fb6b6abfeba0473e222a2ffaad83d194f11866ed35"
assert meta["baseline_v214_bridge_sha256"]==sha(out/"v220-unified/runtime/PongMetalBridge.dylib")
[relative]=meta["all_source_diff"]
assert snap["changes"]=={relative:dict(before=meta["source_baseline_sha256"],after=meta["source_candidate_sha256"])}
assert Path(meta["production_command"]["argv"][6]).resolve()==(w/"rust-package/Cargo.toml").resolve()
assert json.loads(json.dumps(meta["production_command"]).replace(str(w),str(out/"v209-metal-shadows")))==json.loads((out/"v209-metal-shadows/final-rust-command.json").read_bytes())
for name,wanted in meta["regression_evidence"].items():
    assert sha(w/name)==wanted, name
    shutil.copy2(w/name,ev/("rust-"+name))
for name in ("build.json","build-final.py","verify-archive.py","arm64-build.log","final-rust-command.json","final-rust-exit.json"):
    shutil.copy2(w/name,ev/("rust-"+name))
subprocess.run(["cp","-cp",str(archive),str(recipe/archive.name)],check=True)
shutil.copy2(patch,recipe/patch.name)
sel=recipe/"selection.json";s=json.loads(sel.read_bytes())
s["rust"]=dict(file=relative,before=meta["source_baseline_sha256"],after=meta["source_candidate_sha256"],
               patch=patch.name,patch_sha256=meta["patch_sha256"],archive_sha256=meta["archive_sha256"])
sel.write_text(json.dumps(s,indent=2)+"\n")
def run(script,action,log):
    with log.open("w") as output:
        subprocess.run(["/opt/homebrew/bin/python3.13","-IB",str(p/script),action],stdout=output,check=True)
    return json.loads(log.read_bytes())
compiled=run("build-metal.py","build",ev/"combined-bridge-build.json")
assert compiled==run("build-metal.py","verify",ev/"combined-bridge-relink.json")
assert compiled["object_sha256"]==s["objc"]["object_sha256"] and compiled["bridge_sha256"]==sha(recipe/"PongMetalBridge.dylib")
import fcntl
lock=(p/".scope.lock").open("a")
fcntl.flock(lock,fcntl.LOCK_EX)
sc=p/"scope.json";state=json.loads(sc.read_bytes())
assert not state.get("metal")
entry=dict(name="PongMetalBridge.dylib",sha256=compiled["bridge_sha256"],bytes=compiled["bytes"],uuid=compiled["uuid"])
state["metal"]=entry
state["changes"].extend(["Report and propagate the imported IOSurface plane on Metal textures and their views.","Try existing pooled allocations before sizing a new block; recheck spare-pool capacity without constructing unnecessary temporary size lists."])
sc.write_text(json.dumps(state,indent=2)+"\n")
run("stage-metal.py","stage",ev/"combined-runtime-stage.json")
print(json.dumps(entry,sort_keys=True))
