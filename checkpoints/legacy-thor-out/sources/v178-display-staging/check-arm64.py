from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json, subprocess
base=Path("/__THOR_ARCHIVE__/THOR_LEGACY")
old=base/"thor-out/v177-frame-aoss"
staging=base/"thor-out/v178-display-staging"
driver=base/"thor-v178-commits/PongAdreno"
copy=staging/"drivers/PongAdreno"
copy.parent.mkdir(exist_ok=True)
for sibling in ("PongPower","NativeUfs"):
    path=copy.parent/sibling
    if not path.exists():path.symlink_to(old/"device/drivers"/sibling)
report=json.loads((old/"build-tree/build/pong-adreno/build-report.json").read_text())
subprocess.run(["rsync","-a","--exclude=.git",str(driver)+"/",str(copy)+"/"],check=True)
def build(name):
    cmd=[command for command in report["commands"] if f"/submit/{name}.cpp" in " ".join(command)]
    assert len(cmd)==1,(name,len(cmd))
    cmd=cmd[0]
    i=cmd.index("-c")+1
    original=Path(cmd[i]).parent.parent
    cmd=[arg.replace(str(original),str(copy)) for arg in cmd]
    cmd[cmd.index("-o")+1]=str(staging/f"{name}.o")
    subprocess.run(cmd,check=True)
    print(f"PASS {name} target {report['target']}")
with ThreadPoolExecutor(max_workers=3) as executor:
    for result in executor.map(build,["NativeAdrenoPublish","NativeAdrenoMemory","NativeAdrenoUserClient"]):
        pass

