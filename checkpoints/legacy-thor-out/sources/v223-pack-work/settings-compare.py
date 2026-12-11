from pathlib import Path
import struct,hashlib,json,sys,subprocess
def ld_snapshot(path):
    b=Path(path).read_bytes();magic,_,_,kind,n,_,_,_=struct.unpack_from('<8I',b);assert magic==0xfeedfacf and kind==6
    p=32;s={};sigs={}
    for i in range(n):
        c,l=struct.unpack_from('<II',b,p)
        if c==0x19:
            count=struct.unpack_from('<I',b,p+64)[0]
            for j in range(count):
                name,seg,addr,size,off=struct.unpack_from('<16s16sQQI',b,p+72+80*j)
                if not off:continue
                tag=seg.strip(b'\0').decode()+'/'+name.strip(b'\0').decode()
                s[tag]=hashlib.sha256(b[off:off+size]).hexdigest()
        sigs[hex(c),i]=b[p:p+l]
        p+=l
    return s,sigs
a,b=[ld_snapshot(x) for x in sys.argv[1:]]
print('section-differences',[(k,a[0].get(k),b[0].get(k)) for k in set(a[0])|set(b[0]) if a[0].get(k)!=b[0].get(k)])
print('load-command-differences',[k for k in a[1] if a[1][k]!=b[1].get(k)])
