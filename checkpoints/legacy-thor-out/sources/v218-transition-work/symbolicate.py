"""Resolve 22H374 terminal snapshots against their exact local and exported dyld symbols."""
import bisect, json, mmap, re, runpy, struct, uuid, sys, collections
from pathlib import Path
P=Path(__file__).resolve().parent
capture=Path(sys.argv[1])
base=Path('/Volumes/CrystalUpdate22H374.J171J172SystemCryptex/System/Library/Caches/com.apple.dyld/dyld_shared_cache_arm64')
boot=(P/'boot.txt').read_text().strip()
files={};targets=set();slides={}; witness=json.loads((P/'edge.json').read_text())['edge_queue_delays']
V=runpy.run_path(str(P.parent/'v204-freeze-repair-final/verify-captured-trial.py'));rows=V['records_for'](capture)
def fmap(p):
 with open(p,'rb') as f:return mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
main=fmap(base); mainUUID=str(uuid.UUID(bytes=main[88:104])).upper()
for path,row in rows.items():
 if '/ThorSwipeStack-' not in path:continue
 data=V['recovered'](capture,row)
 ls=V['complete_lines'](data)
 if not ls or not data.endswith(b'\n') or ('boot='+boot) not in ls[0] or ls[-1]!=('END '+ls[0][6:]):continue
 m=re.fullmatch(r'CACHE uuid=(\S+) slide=([a-f0-9]+) base=([a-f0-9]+)',next(l for l in ls if l.startswith("CACHE ")));assert m and m[1]==mainUUID
 slide=int(m[2],16); role=V['fields'](ls[0])['role']; slides[role]=slide
 out={}
 for l in ls:
  if not l.startswith('THREAD ') or 'state_kr=0 ' not in l:continue
  fields=V['fields'](l); pc=lambda s:(int(s,16)&0xffffffffffff)-slide
  addrs=[pc(fields['pc']),pc(fields['lr'])-4]+[pc(s)-4 for s in l.partition(' stack=')[2].split()]
  out[int(fields['tid'])]=dict(i=int(fields['i']),run=int(fields['run']),cpu=int(fields['cpu']),addrs=addrs);targets.update(a for a in addrs if 0x180000000<=a<=0x2737c8000)
 files[path]=dict(header=ls[0],threads=out)
for v in witness:
 slide=slides.get(v['role'])
 if slide is None: continue
 v['unslid']={k:[(int(s,16)&0xffffffffffff)-slide for s in v[k].split('/')] for k in ('pc','lr')}
 targets.update(a for addrs in v['unslid'].values() for a in addrs if 0x180000000<=a<=0x2737c8000)
want=sorted(targets)
names={a:(0,'?','') for a in want}
def consider(addr,name,origin):
 i=bisect.bisect_left(want,addr)
 while i<len(want) and want[i]-addr<0x10000:
  a=want[i]
  if addr>names[a][0] or (addr==names[a][0] and not names[a][1].startswith('_') and name.startswith('_')):names[a]=(addr,name,origin)
  i+=1
syms=fmap(str(base)+'.symbols');off,size=struct.unpack_from('<QQ',syms,72); idx,n,st,ss,ent,en=struct.unpack_from('<6I',syms,off)
pages={j for a in want for j in range((a-0x10000)>>16,(a>>16)+1)}
for s,t,sect,desc,val in struct.iter_unpack('<IBBHQ',memoryview(syms)[off+idx:off+idx+16*n]):
 if val>>16 not in pages or (t&0xe)!=0xe or t&0xe0:continue
 name=syms[off+st+s:syms.find(b'\0',off+st+s)].decode(errors='replace')
 consider(val,name,'local')
# Decode exports from the exact image's linkedit. The text index binds addresses to the image.
maps=[]
subs=[base]+[p for p in base.parent.glob(base.name+'.*') if p.is_file() and p.name!=base.name+'.symbols']
for p in subs:
 b=fmap(p);map_off,count=struct.unpack_from('<II',b,16)
 for a,length,fo,maxp,initp in struct.iter_unpack('<QQQII',memoryview(b)[map_off:map_off+32*count]):
  maps.append((a,a+length,fo,b))
def at(addr):
 for a,z,o,md in maps:
  if a <=addr<z: return md, o+(addr-a)
 raise ValueError(hex(addr))
textoff,textcnt=struct.unpack_from('<QQ',main,136)
entries=[]
for j in range(textcnt):
 ofs=textoff+j*32
 u,addr,textsize,pathoff=struct.unpack_from('<16sQII',main,ofs)
 if addr>0:entries.append((addr,addr+textsize,main[pathoff:main.find(b'\0',pathoff)].decode()))
def uleb(buf,c):
 v=0;shift=0
 while True:
  a=buf[c]; c+=1;v|=(a&127)<<shift
  if a<128:return v,c
  shift+=7
def trie(buf,k,baseaddr):
 end,n=uleb(buf,k); child=n+end
 if end:
  flags,f=uleb(buf,n)
  if not flags&8:
   val,f=uleb(buf,f); yield '', baseaddr+val
 kids=buf[child];child+=1
 for i in range(kids):
  stop=buf.index(b'\0',child);edge=buf[child:stop].decode(errors='replace'); node,child=uleb(buf,stop+1)
  for name,val in trie(buf,node,baseaddr):yield edge+name,val
for addr,hi,path in entries:
 if not any(addr<=a<hi for a in want):continue
 md,o=at(addr);cnt,=struct.unpack_from('<I',md,o+16); pos=o+32; link=None;export=None
 for _ in range(cnt):
  cmd,size=struct.unpack_from('<II',md,pos)
  if cmd==0x19:
   seg=md[pos+8:pos+24].split(b'\0')[0];va,vs,fo,fs=struct.unpack_from('<4Q',md,pos+24)
   if seg==b'__LINKEDIT':link=(va,fo)
  if cmd==0x80000033:export=struct.unpack_from('<II',md,pos+8)
  elif cmd in (0x22,0x80000022):export=struct.unpack_from('<II',md,pos+40)
  pos+=size
 if not link or not export or export[1]==0:continue
 try: md,o=at(link[0]+export[0]-link[1])
 except ValueError: print('no export mapping',path,file=sys.stderr);continue
 buf=md[o:o+export[1]]
 for label,val in trie(buf,0,addr):
  if val>>16 in pages:consider(val,label,'export')
def symbol(a):
 if a not in names:return [hex(a),None,None,None]
 sym,name,origin=names[a]; img=next((path.rsplit('/',1)[-1] for l,r,path in entries if l<=a<r),None)
 return [hex(a),img,name if sym else None,a-sym if sym else None]
for v in witness:
 v['symbols']={k:[symbol(a) for a in addrs] for k,addrs in v.get('unslid',{}).items()}
(P/'witness-symbols.json').write_text(json.dumps(witness,indent=1))
for path,info in files.items():
 for th in info['threads'].values():th['stack']=[symbol(a) for a in th.pop('addrs')]
(P/'thread-stacks.json').write_text(json.dumps(files,indent=1))
for file,info in files.items():
 if 'SpringBoard-2' in file:
  for tid,th in info['threads'].items():
   if tid in (253,13552,13571):print(tid,[(x[1],x[2],x[3]) for x in th['stack'][:18]])
print('stacks',len(files),'unique PCs',len(want),'cache text entries',len(entries))
