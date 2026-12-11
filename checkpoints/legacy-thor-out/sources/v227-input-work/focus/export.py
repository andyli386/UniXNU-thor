from pathlib import Path
from hashlib import sha256
import subprocess,shutil,json,difflib
w=Path(__file__).resolve().parent
b=w/'base';c=w/'candidate';r=w/'replay'; r.mkdir(exist_ok=True)
lib='libpong-console-v205.dylib'; h=lambda x:sha256(x.read_bytes()).hexdigest()
baseline={x.name:h(x) for x in b.iterdir() if x.name!=lib}
sources={x.name:h(x) for x in c.iterdir() if x.name!=lib}
pieces=[]
for name in sorted(sources):
 old=b/name;new=c/name
 pieces.extend(difflib.unified_diff(old.read_text().splitlines(True) if old.is_file() else [],new.read_text().splitlines(True),fromfile='a/prepare/collector/'+name if old.is_file() else '/dev/null',tofile='b/prepare/collector/'+name))
patch=w/'collector-source.patch';patch.write_text(''.join(pieces))
for n in baseline:shutil.copy2(b/n,r/n)
for args in [['--check'],[]]:
 subprocess.run(['git','apply','-p3',*args,str(patch)],cwd=r,check=True)
subprocess.run(['bash','build-capture.sh'],cwd=r,check=True)
assert all(h(r/f)==sources[f] for f in sources)
assert (r/lib).read_bytes()==(c/lib).read_bytes()
assert (b/lib).read_bytes()==(w.parent.parent/'v226-unified/runtime'/lib).read_bytes()
payload=h(c/lib)
m=dict(name=lib,bytes=(c/lib).stat().st_size,sha256=payload,payload_sha256=payload,patch_sha256=h(patch),patch_replayed=True,
       uuid=subprocess.check_output(['xcrun','dwarfdump','--uuid',c/lib],text=True).split()[1],
       stage_path='/private/var/thor-console-v227/'+lib,purpose='Persist uncoalesced application role observations on the background journal queue.',
       sources=sources,baseline_sources=baseline)
(w/'collector-release.json').write_text(json.dumps(m,indent=2)+'\n')
print(m['uuid'],m['bytes'],m['payload_sha256'],m['patch_sha256'],h(w/'read-role-history.patch'))
