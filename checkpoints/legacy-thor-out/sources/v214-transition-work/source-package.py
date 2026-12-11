from pathlib import Path
from hashlib import sha256
import subprocess,json,difflib,tempfile,shutil
p=Path(__file__).resolve().parent;base=p.parent/'v210-app-stall';runtime=p/'runtime'
files=sorted(set(f.name for f in runtime.iterdir() if f.suffix in ('.sh','.c','.h')))
patch='';src={}
for name in files:
 old=base/name;new=runtime/name
 oldbytes=old.read_bytes() if old.exists() else b''
 newbytes=new.read_bytes()
 if oldbytes!=newbytes:
  patch+=''.join(difflib.unified_diff(oldbytes.decode().splitlines(keepends=True),newbytes.decode().splitlines(keepends=True),'a/'+name if old.exists() else '/dev/null','b/'+name))
 src[name]=sha256(newbytes).hexdigest()
out=p/'return-tail-v214.patch';out.write_text(patch)
with tempfile.TemporaryDirectory() as tmp:
 tmp=Path(tmp)
 for key in files:
  if (base/key).exists():shutil.copy(base/key,tmp/key)
 subprocess.run(['git','apply','--check',str(out)],check=True,cwd=tmp)
 subprocess.run(['git','apply',str(out)],check=True,cwd=tmp)
 assert all(sha256((tmp/f).read_bytes()).hexdigest()==h for f,h in src.items())
bin=runtime/'libpong-console-v205.dylib';sha=lambda p:sha256(p.read_bytes()).hexdigest()
uid=subprocess.check_output(['dwarfdump','--uuid',str(bin)],text=True).split()[1]
verify=subprocess.run(['codesign','--verify','--strict',str(bin)],check=True)
res={'base':str(base),'baseline_payload_sha256':sha(base/bin.name),'signed_payload':str(bin),'payload_sha256':sha(bin),'macho_uuid':uid,'bits':bin.stat().st_size*8,'patch':str(out),'patch_sha256':sha(out),'build_command':str(runtime/'build-capture.sh'),'patch_replayed':True,'sources':src}
(p/'release.json').write_text(json.dumps(res,indent=2)+'\n')
print(uid,sha(bin),sha(out))
