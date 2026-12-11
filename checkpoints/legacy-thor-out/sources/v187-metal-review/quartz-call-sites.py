from pathlib import Path
from struct import unpack_from
import mmap
from bisect import bisect_right
pool=Path('/Volumes/CrystalUpdate22H374.J171J172SystemCryptex/System/Library/Caches/com.apple.dyld')
maps=[]
for f in pool.glob('dyld_shared_cache_arm64*'):
 if f.suffix=='.symbols':continue
 with f.open('rb') as fd:m=mmap.mmap(fd.fileno(),0,access=mmap.ACCESS_READ)
 if m[:4]!=b'dyld':continue
 off,n=unpack_from('<II',m,16)
 for i in range(n):
  va,sz,fo,_,_=unpack_from('<QQQII',m,off+32*i)
  if sz:maps.append((va,va+sz,m,fo))
maps.sort(key=lambda t:t[0]); vas=[x[0] for x in maps]
def get(va,n):
 idx=bisect_right(vas,va)-1
 if idx<0:return ()
 b,e,m,fo=maps[idx]
 if va+n*4>e:return ()
 return unpack_from('<'+str(n)+'I',m,fo+va-b)
def sign(v,bits):return v-(1<<bits) if v&(1<<(bits-1)) else v
def adr(w,pc):
 imm=sign(((w>>5)&0x7ffff)<<2 | ((w>>29)&3),21)
 return (pc&~4095)+(imm<<12) if w>>31 else pc+imm
targets={0x1e69651f0:'setCompletionQueue:',0x1fa9c04f8:'setCompletionQueue:',0x1e6965ff8:'waitUntilCompleted',0x1faae3d78:'waitUntilCompleted'}
def selector_stub(target,depth=0):
 if depth>1:return None
 regs={}
 for i,w in enumerate(get(target,5)):
  pc=target+4*i;rd=w&31;rn=(w>>5)&31
  if (w&0x1f000000)==0x10000000:regs[rd]=adr(w,pc)
  elif (w&0xffc00000)==0x91000000 and rn in regs:regs[rd]=regs[rn]+((w>>10)&4095)
  elif (w&0xffc00000)==0xf9400000 and rn in regs:
   slot=regs[rn]+8*((w>>10)&4095)
   if rd==1 and slot in targets:return targets[slot]
   regs.pop(rd,None)
  elif w>>26==0x5:return selector_stub(pc+4*sign(w & 0x3ffffff,26),depth+1)
  elif not (w==0xd503201f or (w&0xfffffc1f)==0xd61f0000):return None
  if (w&0xffc00000)==0x91000000 and rd==1 and regs.get(1) in targets:return targets[regs[1]]
 return None
a=0x18433ab48;b=0x18463736c
data=get(a,(b-a)//4)
assert data
calls={}
for i,w in enumerate(data):
 if w>>26 in (5,37):
  pc=a+i*4;dest=pc+4*sign(w&0x3ffffff,26)
  if dest not in calls:calls[dest]=[]
  calls[dest].append(pc)
for target,pcs in calls.items():
 method=selector_stub(target)
 if method:print(method,'stub',hex(target),'callers',','.join(map(hex,pcs)),flush=True)
