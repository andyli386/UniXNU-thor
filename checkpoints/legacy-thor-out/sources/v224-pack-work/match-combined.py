"""Pin a fresh independent build of all interacting resource-driver changes."""
from pathlib import Path
import hashlib,json,fcntl
w=Path(__file__).resolve().parent;p=w.parent/'v224-unified/prepare';s=p/'scope.json'
lock=(p/'.scope.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX)
scope=json.loads(s.read_bytes());audit=json.loads((p/'evidence/combined-radio-objects.json').read_bytes())
for obj,value in audit['objects'].items():
    if obj in scope['changed_objects']:
        scope['independent_driver_objects'][obj]=value
    else:
        base=json.loads((p/'evidence/parent-radio-objects.json').read_bytes())
        assert value==base['objects'][obj],obj
s.write_text(json.dumps(scope,indent=2)+'\n')
