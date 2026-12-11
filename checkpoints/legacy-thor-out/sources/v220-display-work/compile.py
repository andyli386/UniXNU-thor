from pathlib import Path
import hashlib,json,subprocess
p=Path(__file__).resolve().parent
build=p.parent/'v219-unified/build-tree/build/pong-adreno'
commands=json.loads((build/'build-report.json').read_bytes())['commands']
cmd,= [c for c in commands if any(x.endswith('/NativeAdrenoCpu.cpp') for x in c)]
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
for side in ('base','candidate'):
 c=cmd.copy()
 c[next(i for i,s in enumerate(c) if s.endswith('/NativeAdrenoCpu.cpp'))]=str(p/side/'submit/NativeAdrenoCpu.cpp')
 obj=p/'build'/('NativeAdrenoCpu-'+side+'.o');c[c.index('-o')+1]=str(obj);subprocess.run(c,check=True)
 print(side,sha(obj))
 if side=='base':assert obj.read_bytes()==(build/'NativeAdrenoCpu.o').read_bytes()
