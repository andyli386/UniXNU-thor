from pathlib import Path
import runpy,hashlib,tempfile
w=Path(__file__).resolve().parent;o=w.parent
m=runpy.run_path(str(o/'v221-unified/prepare/build-metal.py'))
p=w/'candidate/NativeBridgeMetalFrontend.mm';a=o/'v223-unified/prepare/metal/libpong_metal_bridge.a'
def sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
for i in range(4):
 d=w/('replay-'+str(i));d.mkdir(exist_ok=True);s=d/p.name;s.write_bytes(p.read_bytes())
 obj,dll=m['make'](d,s,a,True);print(i,sha(obj),sha(dll),flush=True)
