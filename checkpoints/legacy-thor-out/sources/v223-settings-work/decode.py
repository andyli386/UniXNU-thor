from pathlib import Path
import mmap, struct, re
base=Path('/Volumes/CrystalUpdate22H374.J171J172SystemCryptex/System/Library/Caches/com.apple.dyld/dyld_shared_cache_arm64')
regions=[]
for f in [base,*sorted(base.parent.glob(base.name+'.[0-9][0-9]*'))]:
 if f.suffix=='.symbols':continue
 with f.open('rb') as fp:b=mmap.mmap(fp.fileno(),0,access=mmap.ACCESS_READ)
 off,n=struct.unpack_from('<II',b,16)
 for a,l,fo,_,_ in struct.iter_unpack('<QQQII',b[off:off+n*32]):regions.append((a,a+l,fo,b))
def string(fmt):
 a=0x180000000+int(fmt,16)
 for lo,hi,fo,b in regions:
  if lo<=a<hi:
   v=b[a-lo+fo:a-lo+fo+450].split(b'\0',1)[0]
   return v.decode() if v.isascii() and all(32<=x<=126 or x in (9,10) for x in v) else ''
 return ''
rows=[]
for l in Path('trace-all.tsv').read_text().splitlines():
 t,pid,typ,tid,fmt,flags,body=l.split('\t')
 txt=' '.join(x.decode() for x in re.findall(rb'[\x20-\x7e]{3,}',bytes.fromhex(body)))
 rows.append((float(t),pid,tid,typ,fmt,flags,string(fmt),txt))
with open('resolved.tsv','w') as w:
 for row in sorted(rows):print(*row,sep='\t',file=w)
