import runpy
from pathlib import Path
from bisect import bisect_right
import re
q=Path('thor-out/v187-metal-review')
s=runpy.run_path(str(q/'quartz-call-sites.py'))
syms=sorted((int(m[1],16),m[2].strip()) for l in (q/'QuartzCore.text-symbols').read_text().splitlines() if (m:=re.match(r'0x([a-f0-9]+):\s+\(__TEXT,__text\)\s+(?:private|external|local)?\s*(.*)',l)))
vs=[v for v,_ in syms]
for l in (q/'QuartzCore.reference-addresses').read_text().splitlines():
 m=re.match(r'(0x[0-9a-f]+) => (0x[0-9a-f]+): (.*)',l)
 if m:s['targets'][int(m[1],16)]=s['targets'][int(m[2],16)]=m[3]
get=s['get'];sg=s['sign'];stub=s['selector_stub']
for pc in [0x1843ae8ac,0x184421654,0x184460758,0x18457bc2c,0x18457e90c,0x1843aedbc]:
 j=bisect_right(vs,pc)-1; start=vs[j];end=vs[j+1];print('\n',syms[j])
 for k,w in enumerate(get(start,(end-start)//4)):
  if w>>26 not in (5,37):continue
  p=start+4*k; dst=p+4*sg(w&0x3ffffff,26)
  if start<=dst<end:continue
  nm=stub(dst)
  if not nm:
   idx=bisect_right(vs,dst)-1
   if idx>=0 and vs[idx]==dst:nm=syms[idx][1]
  if nm and ('command' in nm.lower() or 'commit' in nm.lower() or 'wait' in nm.lower() or 'flush' in nm.lower() or 'handler' in nm.lower() or 'enqueue' in nm.lower() or 'surface' in nm.lower()):print(hex(p),nm)
