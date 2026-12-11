import hashlib,json,subprocess,sys,time
from pathlib import Path
d=Path(__file__).resolve().parent; out=d.parent; recipe=json.loads((out/'v221-graphics-work/build.json').read_bytes()); opt=recipe['link_args']; mode=sys.argv[1]; n=int(sys.argv[2]); folder=d/('ld-'+mode);folder.mkdir(exist_ok=True);file=folder/'PongMetalBridge.dylib'; opt[-1]=str(file)
if mode=='repro':opt[1:1]=[];opt.insert(-2,'-Wl,-reproducible')
if mode=='single':opt.insert(-2,'-Wl,-random_uuid')
for i in range(n):
 subprocess.run(opt,check=True,stdout=subprocess.DEVNULL)
 subprocess.run(['codesign','--force','--sign','-','--pagesize','4096',str(file)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 raw=file.read_bytes(); print(mode,i,hashlib.sha256(raw).hexdigest(),raw[15449252+1960:15449252+1964].hex(),flush=True)
