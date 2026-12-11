from pathlib import Path
import json,hashlib,subprocess
p=Path(__file__).resolve().parent
base=p.parent/'v221-unified'
reldir='device/drivers/PongAdreno/submit/'
name='NativeAdrenoUserClient'
bdir=base/'build-tree/build/pong-adreno'
cmd=next(c for c in json.loads((bdir/'build-report.json').read_bytes())['commands'] if any(w.endswith('/'+name+'.cpp') for w in c))
sha=lambda q:hashlib.sha256(q.read_bytes()).hexdigest()
for k,root in [('baseline',base),('candidate',p)]:
    args=list(cmd); args[args.index('-c')+1]=str(root/reldir/(name+'.cpp'))
    obj=p/(name+'-'+k+'.o');args[args.index('-o')+1]=str(obj)
    subprocess.run(args,check=True)
    print(k,sha(obj),flush=True)
    if k=='baseline':assert sha(obj)==sha(bdir/(name+'.o')),'packaged object differs'
