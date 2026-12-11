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
shutil.copytree(root, copy, symlinks=True, ignore=shutil.ignore_patterns(".git"))
for sibling in ("PongPower", "ArmDTPlatform"):
    (drivers / sibling).symlink_to(root.parent / sibling, target_is_directory=True)
patch = stage / "gpu164-deferred-retire.patch"
for check in (True,False):
    subprocess.run(
        ["/usr/bin/git", "apply", "--whitespace=error"] + (["--check"] if check else []) + [str(patch)],
        cwd=copy, check=True)
report = json.loads((base / "build-tree/build/pong-adreno/build-report.json").read_text())
affected = {"NativeAdrenoRing.cpp","NativeAdrenoSubmit.cpp","NativeAdrenoUserClient.cpp","PongAdrenoCp.cpp","NativeAdrenoPublish.cpp","NativeAdrenoBoard.cpp"}
for original in report["commands"]:
    compiler_sources = [p for p in original if Path(p).name in affected]
    if not compiler_sources:
        continue
    compiler_source, = compiler_sources
    argv = [part.replace(str(root), str(copy)) for part in original]
    if str(root) not in compiler_source or str(copy) not in argv[argv.index(compiler_source.replace(str(root),str(copy)))]:
        raise SystemExit("Compile smoke did not select isolated source")
    obj = driver_root / Path(compiler_source).with_suffix(".o").name
    argv[argv.index("-o")+1] = str(obj)
    subprocess.run(argv, check=True)
    print("Compiled",Path(compiler_source).name,obj.stat().st_size,flush=True)
    affected.remove(Path(compiler_source).name)
if affected:
    raise SystemExit(f"No commands for {affected}")
receipt = subprocess.check_output(["/usr/bin/strings",str(driver_root/"NativeAdrenoPublish.o")], text=True)
if "PONG GPU WAIT V164:" not in receipt:
    raise SystemExit("missing wait receipt in compiled object")
symbol = subprocess.check_output(["/usr/bin/nm","-gj",str(driver_root/"PongAdrenoCp.o")], text=True)
if "_pong_adreno_defer_completed_irq" not in symbol:
    raise SystemExit("missing board IRQ snapshot symbol")
print("V164 ARM64 Adreno deferred retire smoke PASS",flush=True)
