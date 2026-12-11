from pathlib import Path
import csv,mmap,struct,uuid
base=Path('/Volumes/CrystalUpdate22H374.J171J172SystemCryptex/System/Library/Caches/com.apple.dyld/dyld_shared_cache_arm64')
bootdir=Path('recovery-v210-app-20261124T041720Z.GQ2sDZ')
maps=[]
for f in [base,*sorted(base.parent.glob(base.name+'.[0-9][0-9]*'))]:
 if f.suffix=='.symbols':continue
 with f.open('rb') as fp:b=mmap.mmap(fp.fileno(),0,access=mmap.ACCESS_READ)
 off,n=struct.unpack_from('<II',b,16)
 for a,l,fo,_,_ in struct.iter_unpack('<QQQII',b[off:off+n*32]):maps.append((a,a+l,fo,b))
with base.open('rb') as fd:main=mmap.mmap(fd.fileno(),0,access=mmap.ACCESS_READ)
uid=str(uuid.UUID(bytes=main[88:104])).upper()
st=next((bootdir/'Data').rglob('ThorSwipeStack-SpringBoard-16.txt')).read_text()
assert 'CACHE uuid='+uid+' ' in st
def resolve(fmt):
 a=0x180000000+int(fmt,16)
 for lo,hi,fo,b in maps:
  if lo<=a<hi:
   start=a-lo+fo;v=b[start:start+440].split(b'\0',1)[0]
   return v.decode() if v.isascii() and all(32<=x<=126 or x in (9,10) for x in v) else ''
 return ''
rows=sorted([l.rstrip().split('\t',5) for l in Path('v219-rate-work/v218/sb.tsv').open()],key=lambda r:float(r[0]))
with Path('v219-ui-work/producer-formats.tsv').open('w') as out:
 for r in rows:
  if len(r)<5 or r[1]!='5' or r[3]!='256' or not any(a<=float(r[0])<=b for a,b in ((760.222,760.441),(824.828,824.935),(729.400,729.750))):continue
  fmt=resolve(r[4]);out.write('\t'.join([r[0],r[4],fmt[:180],*(r[5:])])+'\n')
