import difflib,hashlib,json,re,subprocess,tempfile
from pathlib import Path
d=Path(__file__).resolve().parent; rel=Path('drivers/PongAdreno/submit/NativeAdrenoUserClient.cpp')
base=d.parent/'v212-integrated/device'/rel
candidate=d/rel.name
patch=d/'0001-search-disjoint-host-sync-ranges.patch'
patch.write_text(''.join(difflib.unified_diff(base.read_text().splitlines(keepends=True),candidate.read_text().splitlines(keepends=True),fromfile='a/'+str(rel),tofile='b/'+str(rel))))
h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(dir=d) as tmp:
    replay=Path(tmp)/rel;replay.parent.mkdir(parents=True);replay.write_bytes(base.read_bytes())
    subprocess.run(['patch','-s','-p1','-i',str(patch)],cwd=tmp,check=True)
    assert h(replay)==h(candidate)
print('base',h(base),'candidate',h(candidate),'patch',h(patch),'object',h(d/'NativeAdrenoUserClient.o'))
