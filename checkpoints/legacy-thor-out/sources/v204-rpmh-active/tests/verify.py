from pathlib import Path
import difflib,json,subprocess
root=Path(__file__).resolve().parents[1]
src=root.parent/"v203-display-120hz"
prefix=Path("device/drivers/PongPower")
build=root/"build"
def run(cmd):
    return subprocess.run(cmd,check=True,capture_output=True,text=True)
diff=[]
for n in ["PongPlatformResources.cpp","ThorActiveTcs.h","README.md"]:
    p=prefix/n
    old=src/p
    diff.extend(difflib.unified_diff(old.read_text().splitlines(True) if old.exists() else [],(root/p).read_text().splitlines(True),fromfile="a/"+str(p) if old.exists() else "/dev/null",tofile="b/"+str(p)))
(root/"0001-use-thor-active-rpmh-tcs.patch").write_text("".join(diff))
run(["git","-C",str(src),"apply","--check",str(root/"0001-use-thor-active-rpmh-tcs.patch")])
fdt=src.parent/"recovery-v199-control-freeze-20261120T042748Z.L8edq7/recovery-live.fdt"
def cells(prop):
    out=run(["/opt/homebrew/bin/fdtget","-t","u",str(fdt),"/soc/rsc@17a00000",prop]).stdout
    return list(map(int,out.split()))
assert cells("qcom,tcs-config")==[2,3,0,2,1,2,3,0,4,1] and cells("qcom,drv-id")==[2] and cells("qcom,tcs-offset")==[0xd00]
assert cells("reg")[4:6]==[0x17a20000,0x10000]
run(["xcrun","clang++","-std=c++17","-fsanitize=address,undefined","-I"+str(root/prefix),str(root/"tests/test-active.cpp"),"-o",str(build/"test-active")])
print(run([str(build/"test-active")]).stdout,flush=True)
args=json.loads((root.parent/"v189-cellular-admission-staging/build/arm64-compile-result.json").read_text())["command"]
args[args.index("-c")+1]=str(root/prefix/"PongPlatformResources.cpp")
args[args.index("-o")+1]=str(build/"PongPlatformResources.o")
args[2:2]=["-I"+str(root/prefix), "-I"+str(src/prefix)]
args=[a.replace("/v188-candidate/","/v203-display-120hz/") for a in args]
p=subprocess.run(args,capture_output=True,text=True)
(build/"arm64.log").write_text(p.stderr)
if p.returncode: raise RuntimeError("\n".join(x for x in p.stderr.splitlines() if "error:" in x))
print("PASS ARM64 PongPlatformResources TU, real Thor APSS DRV2 FDT, patch apply",flush=True)
