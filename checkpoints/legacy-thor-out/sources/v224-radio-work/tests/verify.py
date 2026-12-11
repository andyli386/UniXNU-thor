from pathlib import Path
import subprocess,shutil,hashlib,json,difflib
root=Path(__file__).resolve().parents[1]
out=root.parent
build=root/'build'
base=out/'v223-unified'
rel=Path('device/drivers/PongPower')
overlay=build/'stage/drivers/PongPower'
def run(*args):
    p=subprocess.run(args,capture_output=True,text=True)
    if p.returncode:raise RuntimeError(' '.join(map(str,args))+'\n'+p.stderr[-6000:]+'\n'+p.stdout[-1000:])
    return p.stdout.strip()
donor=out/'v208-cellular-glink/sources'
for n,h in [('qcom_glink_native.c','ab53e6f088b7d12cd130415892529a04ba7773a9'),('qcom_glink_smem.c','38595b4cc175f634ca728dccee45d4d25b1c9846')]:
    assert run('git','hash-object',donor/n)==h
live=out/'v203c-freeze-intake-20261123-131749.T62hzg/recovery-live.fdt'
assert run('fdtget','-t','s',live,'/soc/remoteproc-mss@04080000/glink-edge/qcom,modem_qrtr','qcom,glink-channels')=='IPCRTR'
shutil.copytree(base/rel,overlay,dirs_exist_ok=True)
shutil.copy(base/rel.parent/'PongProbe.h',overlay.parent/'PongProbe.h')
names=['ThorSsctlFields.h','ThorMssChannel.h','ThorMssVersionKernel.inc']
for name in names:shutil.copy(root/rel/name,overlay/name)
args=json.loads((out/'v189-cellular-admission-staging/build/arm64-compile-result.json').read_text())['command']
args=[v.replace('/v188-candidate/','/v209-modem-version-build/') for v in args]
args[args.index('-isysroot')+1]=run('xcrun','--sdk','iphoneos','--show-sdk-path')
args[2:2]=['-I'+str(overlay),'-I'+str(base/rel)]
args[args.index('-c')+1]=str(overlay/'PongPlatformResources.cpp')
args[args.index('-o')+1]=str(build/'PongPlatformResources.o')
run(*args)
obj=build/'PongPlatformResources.o'
assert all(mark in obj.read_bytes() for mark in (b'THOR IPCRTR V216: frame=',b'THOR QRTR V216: credit=',b'THOR QRTR V217: type=',b'THOR QRTR V218: local=',b'THOR IPCRTR V218: frame=',b'THOR IPCRTR V219: frame=',b'THOR QRTR V219: credit=',b'THOR IPCRTR V221: frame=',b'THOR QRTR V221: intent=',b'thor-qrtr-service-window',b'THOR QMI V222:',b'THOR IPCRTR V222:',b'thor-qrtr-ssctl-fields',b'THOR QRTR V223: response=',b'THOR QMI V224:',b'thor-qrtr-pd-state'))
cargs=args.copy()
cargs[cargs.index('clang++')]='clang'
cargs[cargs.index('-std=gnu++17')]='-std=gnu11'
cargs.remove('-fno-rtti')
cargs[cargs.index('-c')+1]=str(overlay/'QcomSmem.c')
cargs[cargs.index('-o')+1]=str(build/'QcomSmem.o')
run(*cargs)
print(run('file',build/'QcomSmem.o'),flush=True)
print(run('file',obj),flush=True)
flags=['-g','-O1','-arch','arm64','-fsanitize=address,undefined','-I'+str(overlay),'-iquote',str(build)]
run('xcrun','clang',*flags,'-c',overlay/'QcomSmem.c','-o',build/'smem.o')
old=out/'v209-cellular-version/tests'
fixture=(old/'ring-integration.cpp').read_text().split('int main()')[0]
(build/'mapped-port.h').write_text(fixture)
snapshot=build/'snapshot'
run('xcrun','clang',*flags,out/'v208-cellular-glink/tests/snapshot.c',build/'smem.o','-o',snapshot)
print(run(snapshot),flush=True)
for test in [old/'version.cpp',old/'ring-integration.cpp',root/'tests/channel.cpp',root/'tests/qrtr.cpp']:
    binary=build/test.stem
    run('xcrun','clang++','-std=c++17',*flags,test,build/'smem.o','-o',binary)
    print(run(binary),flush=True)
patch=[]
for n in names:
    p=base/rel/n; q=root/rel/n
    patch+=list(difflib.unified_diff(p.read_text().splitlines(True) if p.exists() else [],q.read_text().splitlines(True),fromfile='a/'+str(rel/n) if p.exists() else '/dev/null',tofile='b/'+str(rel/n)))
file=root/'0001-query-modem-process-domain.patch'
file.write_text(''.join(patch))
run('git','-C',base,'apply','--check',file)
print('patch',hashlib.sha256(file.read_bytes()).hexdigest(),flush=True)
