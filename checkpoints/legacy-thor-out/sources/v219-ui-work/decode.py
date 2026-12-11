import csv,struct
from pathlib import Path
from collections import defaultdict
folder=Path(__file__).resolve().parent
runs=defaultdict(list)
for line in (folder/'hangs.tsv').read_text().splitlines():
 t,fmt,flags,at,scale,hexbody=line.split();d=bytes.fromhex(hexbody);t=float(t);scale=float(scale);fmt=int(fmt)
 if fmt==0x30e926aa:
  assert d[7:10]==b'\1\0\x08' and len(d)==18
  runs['duration'].append((t,struct.unpack_from('<d',d,10)[0]))
 else:
  assert d[22-2:22]==b'\x02\x08' and d[32-2:32]==b'\x02\x08'
  start,stop=struct.unpack_from('<Q',d,22)[0]*scale,struct.unpack_from('<Q',d,32)[0]*scale
  runs['interval'].append((t,start,stop))
def overlap(a,b,c,d):return max(0,min(b,d)-max(a,c))
launch=list(csv.DictReader((folder.parent/'v219-rate-work/v218/named-physical.csv').open()))
for t,start,stop in sorted(runs['interval']):
 matches=[(td,d) for td,d in runs['duration'] if 0<t-td<0.004]
 assert len(matches)==1 and abs(stop-start-matches[0][1])<0.001 and 0< t-stop <.03
 print(f'runloop start={start:.6f} end={stop:.6f} duration_ms={(stop-start)*1000:.2f} reported_ms={matches[0][1]*1000:.2f}')
 for ev in launch:
  u,a=int(ev['up'])/1e6,int(ev['animate'])/1e6;e=int(ev['enqueued'])/1e6 if ev['enqueued'] else None
  if overlap(start,stop,u,a)>0:
   print(' ',ev['bundle'],f'up->Animate overlap_ms={overlap(start,stop,u,a)*1000:.2f}',f'Animate->next-enqueue overlap_ms={overlap(start,stop,a,e)*1000:.2f}' if e and e>a else '')
