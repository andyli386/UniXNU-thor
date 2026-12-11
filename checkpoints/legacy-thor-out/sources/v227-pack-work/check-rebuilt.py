from pathlib import Path
import json
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v227-unified';p=r/'prepare';e=p/'evidence'
a=json.loads((e/'independent-parent-display.json').read_bytes());b=json.loads((e/'independent-candidate-display.json').read_bytes())
changed=[k for k,v in a.items() if v!=b[k]]
assert len(changed)==1 and changed[0].endswith('/MiniIOMobileFramebuffer.cpo')
env={'__file__':str(p/'audit-driver-objects.py')};exec((p/'audit-driver-objects.py').read_text().split('groups=[]')[0],env)
for k,v in b.items():assert env['sections'](r/'build-tree/build'/k)['__TEXT/__text']==v,k
s=p/'scope.json';d=json.loads(s.read_bytes());d['independent_xnu_text']=b;s.write_text(json.dumps(d,indent=2)+'\n')
