"""Confirm the exact component overlays against the v211 parent before packaging."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
old=root.parent/"v211-cpu-demand"
out=root/"prepare"
def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
def run(argv,cwd=None):
    subprocess.run(argv,cwd=cwd,check=True,stdout=subprocess.DEVNULL)
device=Path("device")
power=device/"drivers/PongPower"
adreno=device/"drivers/PongAdreno/submit/NativeAdrenoPublish.cpp"
work=Path("build-tree/.cache/xnu-work")
fb=Path("iokit/Kernel/MiniIOMobileFramebuffer.cpp")
patches=[p for p in sorted(out.glob("0*.patch"))]
assert len(patches)==6
source_paths=[power/n for n in json.loads((out/"base-inputs.json").read_bytes())]
source_paths.extend((power/"ThorMssChannel.h",adreno,work/fb))
with tempfile.TemporaryDirectory() as temp:
    generated=Path(temp)
    for rel in source_paths:
        (generated/rel).parent.mkdir(parents=True,exist_ok=True)
        if (old/rel).is_file(): shutil.copyfile(old/rel,generated/rel)
    for p,subdir in zip(patches[:5],(device,device,work,device,Path("."))):
        run(["patch","--batch","-s","-p1","-i",str(p)],generated/subdir)
    for rel in source_paths: assert digest(generated/rel)==digest(root/rel),rel
assert digest(root/work/"bsd/kern/kern_exec.c")==digest(old/work/"bsd/kern/kern_exec.c")
assert digest(root/device/"drivers/ArmCpu/PongCpuPolicy.h")==digest(old/device/"drivers/ArmCpu/PongCpuPolicy.h")
assert digest(root/"runtime/thor_metal_pool_payload.h")==digest(root/work/"bsd/kern/thor_metal_pool_payload.h")
audit=json.loads((out/"compiled-object-audit.json").read_text())
expected={"pong-adreno/NativeAdrenoPublish.o","pong-power/PongPlatformResources.o","pong-power/QcomSmem.o",
          "xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/kern_exec.o",
          "xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo"}
changes={n for n,r in audit.items() if r["changed_sections"]}
assert len(audit)==61 and changes==expected,changes
for group,name,library in (("pong-adreno","NativeAdrenoPublish.o","libPongAdrenoPlatform.a"),("pong-power","PongPlatformResources.o","libPongPower.a"),("pong-power","QcomSmem.o","libPongPower.a")):
    d=root/"build-tree/build"/group
    if not (d/library).is_file():
        archives=list(d.glob("*.a"))
        assert len(archives)==1,archives
        library=archives[0].name
    obj=subprocess.check_output(["xcrun","ar","p",str(d/library),name])
    assert obj and obj==(d/name).read_bytes()
evidence=["admission.txt","compiled-object-audit.json","base-inputs.json","turnip-stage.txt","test-admission.py",
          "stage-turnip.py","record-source.py","rebuild.sh"]
files=list(source_paths)+[p.relative_to(root) for p in patches]+[Path("prepare")/n for n in evidence]
files+=sorted(x.relative_to(root) for x in (out/"evidence").iterdir() if x.is_file())
files+=[device/"drivers/ArmCpu/PongCpuPolicy.h",work/"bsd/kern/kern_exec.c",Path("runtime/final-inputs.json"),
        Path("runtime/thor_metal_pool_payload.h"),Path("runtime/libvulkan_freedreno.dylib"),Path("package-v212.py"),Path("verify-channel-receipt.py")]
locked={"parent_sha256":"362a67426ebc096007ea1ee54210f896d68dd609a6ef520391ce189f8cbe6f3a",
        "modified_objects":sorted(changes),"files":{str(rel):digest(root/rel) for rel in sorted(files)}}
(out/"source-lock.json").write_text(json.dumps(locked,indent=2)+"\n")
