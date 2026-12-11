from pathlib import Path
import difflib,json,subprocess
root=Path(__file__).resolve().parents[1]
src=root.parent/'v205-software-display'
prefix=Path('device/drivers/PongPower')
b=root/'build'
def run(c):
    return subprocess.run(c,check=True,capture_output=True,text=True)
d=[]
for name in ('PongPlatformResources.cpp','ThorStagedBcm.h','README.md'):
    old=src/prefix/name
    new=root/prefix/name
    d.extend(difflib.unified_diff(old.read_text().splitlines(True) if old.exists() else [],new.read_text().splitlines(True),
       fromfile='a/'+str(prefix/name) if old.exists() else '/dev/null',tofile='b/'+str(prefix/name)))
patch=root/'0001-observe-staged-bcm.patch'
patch.write_text(''.join(d))
run(['git','-C',str(src),'apply','--check',str(patch)])
fdt=root.parent/'v203c-freeze-intake-20261123-131749.T62hzg/recovery-live.fdt'
def fget(prop):
    return list(map(int,run(['/opt/homebrew/bin/fdtget','-t','u',str(fdt),'/soc/rsc@17a00000',prop]).stdout.split()))
assert fget('qcom,tcs-config')==[2,3,0,2,1,2,3,0,4,1] and fget('qcom,drv-id')==[2]
assert fget('reg')[4:6]==[0x17a20000,0x10000] and fget('qcom,tcs-offset')==[0xd00]
run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined','-I'+str(root/prefix),'-I'+str(src/prefix),str(root/'tests/observe.cpp'),'-o',str(b/'observe')])
print(run([str(b/'observe')]).stdout,flush=True)
args=json.loads((root.parent/'v189-cellular-admission-staging/build/arm64-compile-result.json').read_text())['command']
args[args.index('-c')+1]=str(root/prefix/'PongPlatformResources.cpp')
args[args.index('-o')+1]=str(b/'PongPlatformResources.o')
args[2:2]=['-I'+str(root/prefix),'-I'+str(src/prefix)]
args=[a.replace('/v188-candidate/','/v205-software-display/') for a in args]
p=subprocess.run(args,capture_output=True,text=True)
(b/'compile.log').write_text(p.stderr)
if p.returncode: raise RuntimeError(p.stderr[-3500:])
print('PASS real Thor FDT, patch application and ARM64 iOS kernel TU compile',flush=True)
