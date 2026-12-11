from pathlib import Path
import hashlib,difflib,subprocess,json,shutil
p=Path(__file__).resolve().parent
old=p.parent/'v223-settings-work/candidate'
new=p/'candidate'
patch=p/'0002-window-main-thread-cpu.patch'
entries=[]
files=['build-settings-trace.sh','settings_trace18.c','window_cpu223.h','window_cpu223.m']
for f in files:
 a,b=old/f,new/f
 entries+=list(difflib.unified_diff(a.read_text().splitlines(True) if a.exists() else [],b.read_text().splitlines(True),('a/'+f) if a.exists() else '/dev/null','b/'+f))
patch.write_text(''.join(entries))
replay=p/'replay'
shutil.copytree(p.parent/'v223-settings-work/baseline',replay)
for f in (p.parent/'v223-settings-work/0001-prefetch-general-pages-after-settings-activation.patch',patch):
 subprocess.run(['patch','--batch','-F','0','-p1','-i',str(f)],cwd=replay,check=True)
for f in [*files,'navigation_completion185.h','navigation_completion185.m','general_prefetch223.m']:
 assert (replay/f).read_bytes()==(new/f).read_bytes(),f
subprocess.run(['/bin/bash','build-settings-trace.sh'],cwd=replay,check=True)
lib=new/'runtime/libpong-settings-v185.dylib'
assert (replay/'runtime'/lib.name).read_bytes()==lib.read_bytes()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
r={'file':str(lib),'sha256':sha(lib),'bytes':lib.stat().st_size,'patch':sha(patch),'uuid':subprocess.check_output(['xcrun','dwarfdump','--uuid',str(lib)],text=True).split()[1],'independent_replay':True}
(p/'release.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps(r,indent=2))
