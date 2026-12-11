from pathlib import Path
from hashlib import sha256
import difflib, json, subprocess, shutil
sha=lambda p:sha256(p.read_bytes()).hexdigest()
p=Path.cwd()
c=p/'candidate/prepare/collector';base=p/'base/prepare/collector';rroot=p/'final-replay';r=rroot/'prepare/collector'
sources={f.name:sha(f) for f in sorted(base.iterdir())}
patch=''.join(''.join(difflib.unified_diff((base/n).read_text().splitlines(True),(c/n).read_text().splitlines(True),fromfile='a/prepare/collector/'+n,tofile='b/prepare/collector/'+n)) for n in sources)
patchpath=p/'collector-v220.patch';patchpath.write_text(patch)
shutil.copytree(base,r,dirs_exist_ok=True)
for args in [['git','apply','--check','--unsafe-paths','--directory='+str(rroot),str(patchpath)],['git','apply','--unsafe-paths','--directory='+str(rroot),str(patchpath)]]:
 subprocess.run(args,cwd=rroot,check=True)
for sub,log in [(c,'build.log'),(r,'replay.log')]:
 with (p/log).open('w') as stream:subprocess.run(['bash','build-capture.sh'],cwd=sub,stdout=stream,stderr=subprocess.STDOUT,check=True)
dylib=c/'libpong-console-v205.dylib'
assert all(sha(r/f.name)==sha(f) for f in c.iterdir() if f.is_file())
m={'name':dylib.name,'bytes':dylib.stat().st_size,'sha256':sha(dylib),'uuid':subprocess.check_output(['xcrun','dwarfdump','--uuid',dylib],text=True).split()[1],'stage_path':'/private/var/thor-console-v220/'+dylib.name,'purpose':'Protect full stacks and CRC journals across v202 boots, retain both roles’ registered main states, and preserve sparse source-content observations in existing swipe records.','payload_sha256':sha(dylib),'patch_replayed':True,'patch_sha256':sha(patchpath),'sources':{n:sha(c/n) for n in sources},'baseline_sources':sources}
Path('collector-release.json').write_text(json.dumps(m,indent=2)+'\n')
print(m['uuid'],m['payload_sha256'],m['patch_sha256'])
