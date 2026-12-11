from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile

base, stage = map(Path, sys.argv[1:])
root = base / "device/drivers/PongAdreno"
driver_root = Path(tempfile.mkdtemp(prefix="smoke-", dir=stage))
drivers = driver_root / "drivers"
drivers.mkdir()
copy = drivers / "PongAdreno"
shutil.copytree(root, copy, symlinks=True)
for sibling in ("PongPower", "ArmDTPlatform"):
    (drivers / sibling).symlink_to(root.parent / sibling, target_is_directory=True)
subprocess.run(["patch", "-p1", "-f", "-i", str(stage / "gpu160-adreno.patch")], cwd=copy, check=True)
report = json.loads((base / "build-tree/build/pong-adreno/build-report.json").read_text())
affected = {"NativeAdrenoSubmit.cpp","NativeAdrenoUserClient.cpp","PongAdrenoCp.cpp","NativeAdrenoPublish.cpp","NativeAdrenoBoard.cpp"}
for original in report["commands"]:
    compiler_sources = [p for p in original if Path(p).name in affected]
    if not compiler_sources:
        continue
    compiler_source, = compiler_sources
    argv = [part.replace(str(root), str(copy)) for part in original]
    obj = driver_root / Path(compiler_source).with_suffix(".o").name
    argv[argv.index("-o")+1] = str(obj)
    subprocess.run(argv, check=True)
    print("Compiled",Path(compiler_source).name,obj.stat().st_size,flush=True)
    affected.remove(Path(compiler_source).name)
if affected:
    raise SystemExit(f"No commands for {affected}")
receipt = subprocess.check_output(["/usr/bin/strings",str(driver_root/"NativeAdrenoUserClient.o")], text=True)
if "PONG GPU SUBMIT REJECT V160:" not in receipt:
    raise SystemExit("missing reject receipt in compiled object")
print("V160 ARM64 driver diagnostics smoke PASS",flush=True)
