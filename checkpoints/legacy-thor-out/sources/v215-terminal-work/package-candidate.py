from pathlib import Path
import difflib,subprocess,tempfile,shutil,hashlib,json
p=Path(__file__).resolve().parent
original=p.parent/'v214-transition-work/runtime'
working=p/'candidate'
src=sorted(q.name for q in working.iterdir() if q.is_file() and q.suffix in ('.h','.c','.sh'))
def digest(q):return hashlib.sha256(q.read_bytes()).hexdigest()
def lines(q):return q.read_text().splitlines(True) if q.is_file() else []
parts=[]
for name in src:
 before=original/name;after=working/name
 parts.extend(difflib.unified_diff(lines(before),lines(after),'a/'+name if before.exists() else '/dev/null','b/'+name))
patch=p/'bottom-edge-delayed-main.patch';patch.write_text(''.join(parts))
with tempfile.TemporaryDirectory(dir=p) as td:
 stage=Path(td)/'runtime';shutil.copytree(original,stage)
 subprocess.run(['/usr/bin/patch','-p1','-i',str(patch)],cwd=stage,check=True)
 for name in src:assert (stage/name).read_bytes()==(working/name).read_bytes(),name
 subprocess.run(['bash','build-capture.sh'],cwd=stage,check=True)
 dylib='libpong-console-v205.dylib';assert digest(stage/dylib)==digest(working/dylib)
data={'base':str(original),'candidate_for_future_trial':True,'loaded_by_v215':False,'patch_sha256':digest(patch),'dylib_sha256':digest(working/dylib),'original_sources':{n:digest(original/n) for n in src if (original/n).exists()},'candidate_sources':{n:digest(working/n) for n in src},'trace_sha256':digest(p/'console.tsv')}
(p/'release.json').write_text(json.dumps(data,indent=2)+'\n')
print('PASS: patch replay matched all candidate sources and rebuilt signed arm64 dylib byte-for-byte.',flush=True)
