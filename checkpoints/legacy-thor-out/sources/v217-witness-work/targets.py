"""Summarize the terminal touch sequence using independent per-clock evidence."""
from pathlib import Path
import json, re, subprocess, bisect
from collections import defaultdict
w=Path(__file__).resolve().parent
console=[]
for row in (w/'console.tsv').read_text().splitlines():
 t,line=row.split('\t',1); console.append((int(t),line))
def fields(l): return dict(re.findall(r'(\w+)=([^\s,]+)',l))
def pick(y, l, keys): return [y]+[fields(l).get(k) for k in keys]
roles=[]; touches=[]; finished=[]; scans=[]; probes=[]
for t,l in console:
 if 'THOR APP ROLE V205:' in l:roles.append(pick(t,l,('pid','foreground','name')))
 elif 'Pong Touch: edge ' in l:touches.append(pick(t,l,('event_us','contact','type','x','y','edge_bits','sent')))
 elif 'PONG TOUCH FRAME:' in l: finished.append(pick(t,l,('swap','touch_us','done_us','fp')))
 elif 'THOR SCANOUT V187:' in l: scans.append(pick(t,l,('state','frame','enqueued','written')))
 elif 'THOR GPU V183: owner=backboardd' in l:probes.append(pick(t,l,('phase','inflight','method','swap')))
print('Boot',(w/'boot.txt').read_text().strip())
print('Kernel final',console[-1])
print('Roles',roles[-12:]);print('Touches',touches[-18:]); print('Writes',finished[-8:]); print('Scans',scans[-8:]);print('GPU',probes[-6:])
for output in subprocess.check_output([w/'edge-replay',w/'console.tsv'],text=True).splitlines():
 if output.startswith('up='):
  q=fields(output);t,pid=int(q['up']),q['pid']
  role=[r for r in roles if r[1]==pid and r[0]<=t]
  after=[r for r in roles if r[0]>t and r[1]==pid and r[2]=='0']
  print('Eligible bottom release',t,'pid',pid,'name',role[-1][3] if role else None,'next matching background',after[0][0] if after else None)
print('Witness',json.loads((w/'edge.json').read_text()))
