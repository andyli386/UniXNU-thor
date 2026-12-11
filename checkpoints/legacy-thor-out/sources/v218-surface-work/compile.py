import json,shutil,subprocess,concurrent.futures
from pathlib import Path
p=Path(__file__).resolve().parent
b=p.parent/'v217-unified'
old=b/'device/drivers/PongAdreno'
new=p/'build/drivers/PongAdreno'
shutil.copytree(old,new,ignore=shutil.ignore_patterns('.git'),dirs_exist_ok=True,symlinks=True)
for sibling in ('PongPower','ArmDTPlatform'):
    f=new.parent/sibling
    if not f.exists(): f.symlink_to(old.parent/sibling,target_is_directory=True)
for f in (p/'candidate/submit').glob('*'):shutil.copy2(f,new/'submit'/f.name)
commands=json.loads((b/'build-tree/build/pong-adreno/build-report.json').read_text())['commands']
names={'NativeAdrenoCpu.cpp','NativeAdrenoMemory.cpp','NativeAdrenoUserClient.cpp','NativeAdrenoPublish.cpp','NativeAdrenoVm.cpp','NativeAdrenoSubmit.cpp'}
def run(item):
    name,cmd=item
    args=[s.replace(str(old),str(new)) for s in cmd]
    obj=p/'build'/(name+'.o')
    args[args.index('-o')+1]=str(obj)
    proc=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    (p/'build'/(name+'.log')).write_text(proc.stdout)
    assert proc.returncode==0,(name,proc.stdout[-2400:])
    return subprocess.check_output(['/usr/bin/file',str(obj)],text=True).strip()
jobs=[(Path(s).name,c) for c in commands for s in c if Path(s).name in names]
assert len(jobs)==len(names)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as workers:
    for result in workers.map(run,jobs):print(result,flush=True)
refs=subprocess.check_output(['nm','-uj',str(p/'build/NativeAdrenoMemory.cpp.o')],text=True).splitlines()
exports=subprocess.check_output(['nm','-gj',str(p/'build/NativeAdrenoCpu.cpp.o')],text=True).splitlines()
for k in ('NativeAdrenoMaintainPhysicalSpans','NativeAdrenoParallelCacheWorkerReady'):
    assert any(k in ref and ref in exports for ref in refs),k
print('PASS 6 exact v217 ARM64 XNU compiles and interobject symbol ABI',flush=True)
