from pathlib import Path
import hashlib,json,subprocess
p=Path(__file__).resolve().parent
build=next((p.parent/'v220-unified/build-tree/build/xnu/ios-obj').rglob('MiniIOSurface.cpo.json'))
db=json.loads(build.read_text().strip().removesuffix(','))
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
for side in ['base','candidate']:
 src=p/side/'MiniIOSurface.cpp';dst=p/'build'/('MiniIOSurface-'+side+'.cpo')
 args=db['arguments'].copy();args[args.index('-o')+1]=str(dst)
 ov=p/'build'/(side+'.overlay.json')
 ov.write_text(json.dumps({'version':0,'use-external-names':False,'roots':[{'type':'file','name':db['file'],'external-contents':str(src)}]}))
 args+=['-ivfsoverlay',str(ov)]
 subprocess.run(args,cwd=db['directory'],check=True)
 print(side,sha(dst),flush=True)
 if side=='base':
  orig=build.with_suffix('')
  print('v220-built',sha(orig),flush=True)
  if orig.read_bytes()!=dst.read_bytes():
   def textdump(obj):
    return subprocess.check_output(['xcrun','llvm-objdump','-s','--section=__text',str(obj)]).split(b'Contents of section __TEXT,__text:')[-1]
   assert textdump(dst)==textdump(orig)
   print('v220 __TEXT,__text exact',flush=True)
