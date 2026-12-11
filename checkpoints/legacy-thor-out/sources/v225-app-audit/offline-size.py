from pathlib import Path
import json, sys, struct, types
sys.path.insert(0,'../../pub-thor-branches-20261117/native-app-helper-source/tools/apfs')
import apfs
from dmg import read_gpt,APFS_PART_TYPE
p=Path('../userdata-ipados18-v24.img');f=apfs.RawImage(str(p)); raw=f.read(0,4096)
apps=json.loads(Path('inventory.json').read_text())
out={}
for i in range(struct.unpack_from('<I',raw,12)[0]):
 name,offset,length,*_=struct.unpack_from('<32sQQII',raw,24+128*i);name=name.decode().strip(chr(0))
 window=apfs.PartitionImage(f,types.SimpleNamespace(offset=offset,length=length))
 if window.read(512,8)==b'EFI PART':
  gpt=next(p for p in read_gpt(window) if p.type_guid==APFS_PART_TYPE)
  window=apfs.PartitionImage(window,gpt)
 apfs.open_image=lambda _:window
 c=apfs.Container(str(p));v=c.volumes()[0];result={}
 for bundle,id,exe,digest in apps:
  for sub in ['Applications/'+bundle+'/'+exe,'System/Applications/'+bundle+'/'+exe,'System/Library/AppPlaceholders/'+bundle+'/'+exe]:
   try: entry=v.lookup(sub)
   except apfs.ApfsError as ex:
    result['metadata_error']=str(ex);break
   if entry:
    ino=v.inode(entry[0]);
    if ino.is_reg:result[id]=(sub,ino.size)
 out[name]=(v.volname,result)
print(json.dumps(out))
