from pathlib import Path
import sys,struct,zipfile,plistlib,json,hashlib
import argparse
args=argparse.ArgumentParser()
args.add_argument('--baseline', type=Path, required=True)
args.add_argument('--system', type=Path, required=True)
args.add_argument('--ipa', type=Path, required=True)
args.add_argument('--report', type=Path, required=True)
opt=args.parse_args()
sys.path.insert(0,'src/UniXNU-thor/tools/apfs')
import apfs
c1=apfs.Container(str(opt.baseline));c2=apfs.Container(str(opt.system))
v1=apfs.pick_volume(c1,None);v2=apfs.pick_volume(c2,None)
assert v1.vol_uuid==v2.vol_uuid
app='Applications/ThorDialer.app'
assert not v1.lookup(app)
files=['Info.plist','ThorDialer','_CodeSignature/CodeResources']
with zipfile.ZipFile(opt.ipa) as z:
 for rel in files:
  n=v2.inode(v2.lookup(app+'/'+rel)[0]);assert n.contents()==z.read('Payload/ThorDialer.app/'+rel) and n.owner in (0,501) and not n.mode&0o022
assert plistlib.loads(v2.inode(v2.lookup(app+'/Info.plist')[0]).contents())['CFBundleDisplayName']=='拨号'
a1=v1.lookup('Applications')[0];a2=v2.lookup('Applications')[0]
assert a1==a2 and set(v2.dir_entries(a2))-set(v1.dir_entries(a1))=={next(i for i in v2.dir_entries(a2) if i[0]=='ThorDialer.app')}
assert not set(v1.dir_entries(a1))-set(v2.dir_entries(a2))
def index(v):
 return {bytes(k):hashlib.sha256(val).digest() for k,val in v.tree.iter_all()}
old=index(v1);new=index(v2)
changed={struct.unpack_from('<Q',k)[0]&apfs.OBJ_ID_MASK for k in old.keys()|new.keys() if old.get(k)!=new.get(k)}
def names(v):
 result={}
 def tree(path,obj):
  result[obj]=path
  for name,n,d in v.dir_entries(obj):
   child=path+'/'+name
   result[n]=child
   if d==4:tree(child,n)
 tree('',2);return result
# Only walk parent chains for the objects that actually changed.
def resolve(v,oid):
 n=v.inode(oid)
 if not n:return None
 if oid==2:return '/'
 chain=[]
 while oid!=2:
  p=n.parent_id
  hits=[s for s,k,_ in v.dir_entries(p) if k==oid]
  if not hits:return None
  chain.append(hits[0]);oid=p;n=v.inode(oid)
 return '/'+ '/'.join(reversed(chain))
rows=[dict(id=k,before=resolve(v1,k),after=resolve(v2,k)) for k in sorted(changed)]
opt.report.write_text(json.dumps(rows,ensure_ascii=False,indent=1)+'\n')
for row in rows:print(row,flush=True)
allowed={'/','/Applications','/Applications/ThorDialer.app'}
others=[path for row in rows for path in (row['before'],row['after']) if path and path not in allowed and not path.startswith(('/Applications/ThorDialer.app/','/.fseventsd'))]
assert not others, others
print('catalogue records examined',len(old),len(new),'changed objects',len(changed))
c1.close();c2.close()
