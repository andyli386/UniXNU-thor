from pathlib import Path
import hashlib,json
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v227-unified';p=r/'prepare';g=o/'v227-display-work'
s=p/'scope.json';d=json.loads(s.read_bytes());a='pong-adreno/'
def sha(f):
 with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
for n in ('ArmSmmu4KLive','NativeAdrenoSmmuMemory','NativeAdrenoVm'):
 key=a+n+'.o'
 if key not in d['changed_objects']: d['changed_objects'].append(key)
 d['independent_driver_objects'][key]=sha(g/(n+'.arm64.o'))
s.write_text(json.dumps(d,indent=2)+'\n')
e=w/'evidence.json';x=json.loads(e.read_bytes())
x['tables']={n:'v227-display-work/'+n for n in ('stage-tables.py','compile-tables.py','compile-tables.status','test-tables.c','test-tables.py','tables-normal.log','tables-asan.log','tables-repeat.log','tables.status')}
e.write_text(json.dumps(x,indent=2)+'\n')
