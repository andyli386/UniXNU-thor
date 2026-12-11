from pathlib import Path
import subprocess,struct,json,hashlib,re
base=Path('../v151-balanced-rows/runtime/thor-apps-install')
blob=base.read_bytes()
nm=subprocess.check_output(['xcrun','nm','-nm',str(base)],text=True)
address=int(next(x.split()[0] for x in nm.splitlines() if x.endswith(' _apps')),16)
hdr=struct.unpack_from('<8I',blob)
segs=[]; at=32
for _ in range(hdr[4]):
 cmd,size=struct.unpack_from('<II',blob,at)
 if cmd==0x19:
  vm,vs,offset,n=struct.unpack_from('<4Q',blob,at+24);segs.append((vm,vm+n,offset))
 at+=size
def fileat(a):return next(offset+a-vm for vm,z,offset in segs if vm<=a<z)
def string(a):
 i=fileat(a);return blob[i:blob.index(0,i)].decode()
apps=[]
for i in range(36):
 b,id,e,d=struct.unpack_from('<QQQ32s',blob,fileat(address+56*i));apps.append([string(b),string(id),string(e),d.hex()])
assert len(set(a[1] for a in apps))==36 and all(a[0].endswith('.app') for a in apps)
Path('app-inventory.inc').write_text(''.join('{ %s, %s, %s, {%s} },\n'%(*(json.dumps(s) for s in a[:3]),','.join('0x'+a[3][i:i+2] for i in range(0,64,2))) for a in apps))
Path('inventory.json').write_text(json.dumps(apps,indent=1))
print('v224 signed binary',len(blob),hashlib.sha256(blob).hexdigest(),'36 records')
