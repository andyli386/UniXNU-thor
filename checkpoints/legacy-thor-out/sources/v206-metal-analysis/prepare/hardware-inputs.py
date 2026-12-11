"""Install the one changed signed payload in the isolated v204 tree."""
import hashlib,json,re,shutil,subprocess
from pathlib import Path
out=Path(__file__).resolve().parents[1]
base=out.parent/'v204-freeze-repair-final'
H=lambda b:hashlib.sha256(b).hexdigest()
assert (out/'prepare/ready.ok').exists()
receipt=json.loads((base/'runtime/final-inputs.json').read_bytes())
bridge='PongMetalBridge.dylib'
binary=out/'candidate'/bridge
record=json.loads((out/'products.json').read_bytes())
assert record['control']['sha256']==receipt['payloads'][bridge]['sha256']
sha=H(binary.read_bytes())
assert sha==record['candidate']['sha256']
subprocess.run(['codesign','--verify','--strict',binary],check=True)
assert (out/'test.status').read_text().strip()=='0'
shutil.copy2(binary,out/'runtime'/bridge)
old_dir=receipt['pool_path']
directory='/private/var/thor-metal-pool-v206-'+sha[:16]
receipt['pool_path']=directory
receipt['payloads'][bridge]={**record['candidate'],'bytes':binary.stat().st_size}
(out/'runtime/final-inputs.json').write_text(json.dumps(receipt,indent=2)+'\n')
old=(base/'runtime/thor_metal_pool_payload.h').read_text()
new=old.replace(str(base/'runtime'),str(out/'runtime')).replace(Path(old_dir).name,Path(directory).name)
new,n=re.subn(r'(?m)^#define THOR_METAL_POOL_PAYLOAD_BYTES [0-9]+u$',f'#define THOR_METAL_POOL_PAYLOAD_BYTES {binary.stat().st_size}u',new)
assert n==1 and new.count(str(out/'runtime'))==2 and new.count(Path(directory).name)==1
for f in ['runtime/thor_metal_pool_payload.h','build-tree/.cache/xnu-work/bsd/kern/thor_metal_pool_payload.h']:
 (out/f).write_text(new)
for n,data in receipt['payloads'].items():assert H((out/'runtime'/n).read_bytes())==data['sha256']
print('updated',directory)
