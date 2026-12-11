import os,shutil,subprocess,sys,hashlib,json
from pathlib import Path
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v225-unified';v=o/'v226-unified';d=w/'independent/device';t=w/'independent/build-tree'; result={}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for mode,target in [('control',r),('candidate',v)]:
 if mode=='candidate':
  for f in (w/'b/device/drivers/NativeUfs').iterdir(): shutil.copyfile(f,d/'drivers/NativeUfs'/f.name)
 env=dict(os.environ,PONG_SHENG_ROOT=str(r/'build-tree'),CCC_OVERRIDE_OPTIONS='+-fmacro-prefix-map='+str(d)+'='+str(target/'device'))
 run=subprocess.run([sys.executable,'-IB',d/'scripts/build-pong-ufs-ipados18-macos.py','--tree',t],capture_output=True,text=True,env=env)
 (w/(mode+'.log')).write_text(run.stderr+'\n'+run.stdout)
 if run.returncode:sys.exit(run.returncode)
 obj=t/'build/native-ufs/PongUfsTransport.o'
 result[mode]=sha(obj)
 if mode=='control': assert result[mode]==sha(r/'build-tree/build/native-ufs/PongUfsTransport.o'),result
 shutil.copyfile(obj,w/(mode+'.o'))
(w/'compile.json').write_text(json.dumps(result,indent=2))
