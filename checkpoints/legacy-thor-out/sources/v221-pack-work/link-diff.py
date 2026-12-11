from pathlib import Path
import struct,hashlib,sys
A=Path(sys.argv[1]).read_bytes();B=Path(sys.argv[2]).read_bytes()
def sections(b):
 n=struct.unpack_from('<I',b,16)[0];pos=32;data={}
 for i in range(n):
  cmd,sz=struct.unpack_from('<II',b,pos)
  if cmd==25:
   nsect=struct.unpack_from('<I',b,pos+64)[0]
   for j in range(nsect):
    sec,seg,aa,size,off=struct.unpack_from('<16s16sQQI',b,pos+72+80*j)
    if off:data[seg.strip(b'\0').decode()+'/'+sec.strip(b'\0').decode()]=(off,size,hashlib.sha256(b[off:off+size]).hexdigest())
  pos+=sz
 return data
a,b=sections(A),sections(B)
for k in a:
 if a[k]!=b[k]:print(k,a[k][:2],b[k][:2])
print('length',len(A),len(B),'first',next((i for i,(a,b) in enumerate(zip(A,B)) if a!=b),None))
