"""Pin whole-archive, UFS, and framebuffer cross-build results into the release scope."""
from pathlib import Path
import hashlib,json
w=Path(__file__).resolve().parent;p=w.parent/'v226-unified/prepare';f=p/'scope.json';s=json.loads(f.read_bytes())
arc=json.loads((p/'evidence/candidate-power-adreno.json').read_bytes())
ufs=json.loads((p/'evidence/candidate-ufs.json').read_bytes())
all_objects=arc['objects'] | ufs['objects']
for k,v in s['independent_driver_objects'].items():assert all_objects[k]==v,(k,v,all_objects[k])
for k in s['changed_objects']:
    if k.startswith(('native-ufs/','pong-adreno/','pong-power/')):
        s['independent_driver_objects'][k]=all_objects[k]
s['independent_xnu_text']={k:v for k,v in json.loads((p/'evidence/candidate-display-text.json').read_bytes()).items() if k in s['changed_objects']}
assert s['independent_driver_objects']['native-ufs/PongUfsTransport.o']=='ebace91bbfed3a942570b56ba48a4bd80ec63a74f266ee35ae0fe1ea5da2657b'
f.write_text(json.dumps(s,indent=2)+'\n')
