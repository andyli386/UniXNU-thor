from pathlib import Path
import json
import shutil
import subprocess
import concurrent.futures

out = Path(__file__).resolve().parent
base = out.parent / 'v165-graphics-cellular'
original = base / 'device/drivers/PongAdreno'
smoke = out / 'smoke' / 'drivers'
smoke.mkdir(parents=True, exist_ok=True)
target = smoke / 'PongAdreno'
shutil.copytree(original,target,ignore=shutil.ignore_patterns('.git'),symlinks=True)
for sibling in ('PongPower','ArmDTPlatform'):
    (smoke / sibling).symlink_to(original.parent / sibling,target_is_directory=True)
patch = out / 'gpu166-indexed-import-cache.patch'
subprocess.run(['/usr/bin/git','apply','--whitespace=error',str(patch)],cwd=target,check=True)
record = json.loads((base / 'build-tree/build/pong-adreno/build-report.json').read_text())
names = {'NativeAdrenoCpu.cpp','NativeAdrenoMemory.cpp','NativeAdrenoPublish.cpp','NativeAdrenoVm.cpp'}
jobs = {}
for command in record['commands']:
    sources = [part for part in command if Path(part).name in names]
    if not sources:
        continue
    source, = sources
    filename = Path(source).name
    assert str(original) in source and filename not in jobs
    args = [part.replace(str(original),str(target)) for part in command]
    args[args.index('-o')+1] = str(out / (filename+'.o'))
    jobs[filename] = args
assert jobs.keys() == names, jobs.keys()
def compile_source(item):
    name,args = item
    p = subprocess.run(args,capture_output=True,text=True)
    (out / (name+'.compile.log')).write_text(p.stdout+p.stderr)
    if p.returncode:
        raise SystemExit(f'{name} failed {p.returncode}: {p.stderr[-4000:]}')
    return name
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    for name in pool.map(compile_source,jobs.items()):
        print('Compiled',name,flush=True)
symbols = subprocess.check_output(['/usr/bin/nm','-gj',str(out/'NativeAdrenoCpu.cpp.o')],text=True)
import_ref = subprocess.check_output(['/usr/bin/nm','-uj',str(out/'NativeAdrenoMemory.cpp.o')],text=True)
needed = next(s for s in symbols.splitlines() if 'NativeAdrenoMaintainPhysicalSpans' in s)
assert needed in import_ref, 'Mismatched prepared-cache kernel ABI'
receipt = subprocess.check_output(['/usr/bin/strings',str(out/'NativeAdrenoCpu.cpp.o')],text=True)
assert 'indexed_v166=%u' in receipt
print('v166 ARM64 indexed cache compile and symbol check PASS',flush=True)
