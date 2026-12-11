"""Validate the two collectors and install a reproducible source delta of the approved role observer."""
from pathlib import Path
import argparse,difflib,hashlib,json,subprocess,shutil
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v227-unified';p=r/'prepare';b=o/'v226-unified';base=o/'v220-unified/prepare/collector'
parser=argparse.ArgumentParser();parser.add_argument('candidate',type=Path);parser.add_argument('sha');parser.add_argument('uuid');a=parser.parse_args()
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def one(file,old,new):
 s=file.read_text();assert s.count(old)==1,(file,old);file.write_text(s.replace(old,new))
name='libpong-console-v205.dylib';m=p/'collector';m.mkdir()
assert (base/name).read_bytes()==(b/'runtime'/name).read_bytes()
old=json.loads((o/'v220-unified/prepare/evidence/collector-release.json').read_bytes())
assert {n:sha(base/n) for n in old['sources']}==old['sources']
source={f.name:sha(f) for f in a.candidate.iterdir() if f.is_file() and f.suffix in ('.sh','.h','.c')}
assert old['sources'].keys()<=source.keys() and 'build-capture.sh' in source
patch=[]
for n in sorted(source):
 src=a.candidate/n;dst=m/n;shutil.copy2(src,dst)
 prev=base/n
 t=src.read_text().splitlines(True);v=prev.read_text().splitlines(True) if prev.is_file() else []
 patch.extend(difflib.unified_diff(v,t,fromfile='a/prepare/collector/'+n if prev.is_file() else '/dev/null',tofile='b/prepare/collector/'+n))
focus=a.candidate.parent;contract=json.loads((focus/'collector-release.json').read_bytes())
assert contract['sources']==source and contract['baseline_sources']==old['sources'] and contract['patch_replayed']
patchfile=p/'evidence/collector-source.patch';shutil.copy2(focus/'collector-source.patch',patchfile)
assert sha(patchfile)==contract['patch_sha256']
shutil.copy2(a.candidate/name,m/name)
assert sha(m/name)==a.sha==contract['payload_sha256']
uuid=subprocess.check_output(['xcrun','dwarfdump','--uuid',str(m/name)],text=True).split()[1];assert uuid==a.uuid==contract['uuid']
ent={k:contract[k] for k in ['name','sha256','uuid','bytes','stage_path','purpose']};purpose=ent['purpose']
assert ent['bytes']==(m/name).stat().st_size
shutil.copy2(focus/'collector-release.json',p/'evidence/collector-release.json')
s=p/'scope.json';d=json.loads(s.read_bytes());assert 'collector' not in d and ent['stage_path']==d['collector_path']
d['collector']=ent;d['changes'].append(purpose);s.write_text(json.dumps(d,indent=2)+'\n')
one(p/'stage-path.py','if not wanted:','if not wanted or scope.get("collector"):')
one(p/'stage-collector.py','baseline_dir = base / "prepare/collector"','baseline_dir = root.parent / "v220-unified/prepare/collector"')
one(p/'stage-collector.py','wanted = previous.copy()\nwanted["payloads"] = dict(previous["payloads"])','wanted = json.loads((runtime / "final-inputs.json").read_bytes())')
subprocess.run(['/opt/homebrew/bin/python3.13','-IB',p/'stage-collector.py','stage'],check=True)
