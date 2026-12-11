import bisect, mmap,struct,sys
from pathlib import Path
from collections import deque
base=Path('/Volumes/CrystalUpdate22H374.J171J172SystemCryptex/System/Library/Caches/com.apple.dyld/dyld_shared_cache_arm64')
def fmap(p):
 with open(p,'rb') as f:return mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
def cs(md,p):return md[p:md.find(b'\0',p)].decode(errors='replace')
maps=[]
main=fmap(base)
for p in [base]+[p for p in base.parent.glob(base.name+'.*') if p.is_file() and p.name!=base.name+'.symbols']:
 b=fmap(p);s,n=struct.unpack_from('<II',b,16)
 for a,z,o,*_ in struct.iter_unpack('<QQQII',b[s:s+32*n]):maps.append((a,a+z,o,b))
def at(v):
 for a,h,s,b in maps:
  if a<=v<h:return b,s+v-a
 raise ValueError(hex(v))
textoff,textcnt=struct.unpack_from('<QQ',main,136)
for i in range(textcnt):
 u,a,z,p=struct.unpack_from('<16sQII',main,textoff+32*i)
 if cs(main,p).endswith('/QuartzCore'):break
md,o=at(a);pos=o+32;secs={}
for j in range(struct.unpack_from('<I',md,o+16)[0]):
 cmd,size=struct.unpack_from('<II',md,pos)
 if cmd==25:
  for k in range(struct.unpack_from('<I',md,pos+64)[0]):
   sec,seg,va,vs=struct.unpack_from('<16s16sQQ',md,pos+72+80*k)
   secs[seg.rstrip(b'\0').decode()+','+sec.rstrip(b'\0').decode()]=(va,vs)
 pos+=size
syms=fmap(str(base)+'.symbols');off,sz=struct.unpack_from('<QQ',syms,72); idx,n,st,ss,ent,en=struct.unpack_from('<6I',syms,off)
names=[]
lo,ln=secs['__TEXT,__text']
for s,t,sect,d,val in struct.iter_unpack('<IBBHQ',memoryview(syms)[off+idx:off+idx+16*n]):
 if (t&0xe)==0xe and (t&0xe0)==0 and lo<=val<lo+ln:names.append((val,cs(syms,off+st+s)))
names.sort();locs=[x[0] for x in names]
def label(a):
 i=bisect.bisect_right(locs,a)-1
 return names[i][1]+'+'+hex(a-names[i][0]) if i>=0 else '?'
targets=set(int(v,16) for v in sys.argv[1:])
b,o=at(lo);rs=[(0,0)]*32
for ix,(w,) in enumerate(struct.iter_unpack('<I',memoryview(b)[o:o+ln])):
 pc=lo+ix*4;rd=w&31;rn=(w>>5)&31
 if w&0x9f000000==0x90000000:
  delta=((((w>>5)&0x7ffff)<<2)|((w>>29)&3))
  if delta&(1<<20):delta-=1<<21
  rs[rd]=((pc&~0xfff)+(delta<<12),pc)
 elif w&0xff000000 in (0x91000000,0xb9000000,0xf9000000,0x39000000,0x79000000):
  page,prev=rs[rn];imm=(w>>10)&4095;add=w&0xff000000==0x91000000
  if not add:imm<<=w>>30
  dst=page+imm
  if dst in targets and (pc-prev)<200:
   print('CODE',hex(pc),hex(dst),hex(w),label(pc))
 if w&0xfc000000 in (0x94000000,0x14000000):
  imm=w&0x3ffffff
  if imm&0x2000000:imm-=0x4000000
  dst=pc+4*imm
  if dst in targets: print('BRANCH',hex(pc),hex(dst),label(pc))
for sec,(a,z) in secs.items():
 if sec.startswith('__TEXT') or z>30000000:continue
 b,o=at(a)
 for i in range(0,z-7,8):
  w=struct.unpack_from('<Q',b,o+i)[0]
  for dst in [w&0xfffffffff,0x180000000+(w&0xffffffff),0x180000000+(w&0x3ffffffff)]:
   if dst in targets:
    print('DATA',hex(a+i),sec,hex(w),hex(dst))
