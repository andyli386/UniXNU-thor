from pathlib import Path
import shutil,subprocess,json,hashlib,concurrent.futures
p=Path(__file__).resolve().parent
base=p.parent/'v218-unified'
old=base/'device/drivers/PongAdreno'
b=p/'build/drivers/PongAdreno'
shutil.copytree(old,b,ignore=shutil.ignore_patterns('.git'),dirs_exist_ok=True,symlinks=True)
for n in ('PongPower','ArmDTPlatform'):
 l=b.parent/n
 if not l.exists():l.symlink_to(old.parent/n,target_is_directory=True)
for f in (p/'candidate/submit').iterdir():shutil.copy2(f,b/'submit'/f.name)
cmds=json.loads((base/'build-tree/build/pong-adreno/build-report.json').read_bytes())['commands']
def run(n):
 c=next(c for c in cmds if any(w.endswith('/'+n+'.cpp') for w in c))
 c=[w.replace(str(old),str(b)) for w in c]
 o=p/'build'/(n+'.o');c[c.index('-o')+1]=str(o)
 sub=subprocess.run(c,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True);(p/'build'/(n+'.log')).write_text(sub.stdout)
 assert sub.returncode==0,(n,sub.stdout[-2500:])
 return n+' '+hashlib.sha256(o.read_bytes()).hexdigest()
with concurrent.futures.ThreadPoolExecutor() as pool:
 for v in pool.map(run,['NativeAdrenoPublish','NativeAdrenoMemory']):print(v,flush=True)
