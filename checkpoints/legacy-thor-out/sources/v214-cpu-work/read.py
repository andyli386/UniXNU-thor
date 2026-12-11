from pathlib import Path
from collections import Counter
import sys,runpy,json,re
w=Path(__file__).resolve().parent
p=Path(sys.argv[1]).resolve()
m=json.loads((p/'manifest.json').read_bytes())
assert (p/'capture.status').read_text().strip()=='0' and m['verified_zero_writes'] and not m['device_writes']
clock=runpy.run_path(str(w.parent/'v206-cadence/console-clock.py'));common=clock['common'];rows=common['records_for'](p);u=m['volumes']['Data']['app_diagnostics_darwin_boot'].upper()
lines,latest,nxt=clock['console'](p,rows,u)
assert len(latest)==2 and set(latest.values())=={u} and not nxt
(w/'console.tsv').write_text(''.join(f'{t}\t{s}\n' for t,s in lines))
votes=[];touch=[];progress=[]
for t,s in lines:
 f=common['fields'](s)
 if s.startswith('THOR CPU V213:'):votes.append(dict(console_us=t,**{k:int(v,0) for k,v in f.items()}))
 elif 'Pong Touch: edge ' in s and f.get('sent')=='1':touch.append(dict(console_us=t,**{k:int(f[k]) for k in ('event_us','contact','type','x','y')}))
 elif s.startswith(('THOR SCANOUT ','PONG TOUCH FRAME: ','THOR FRAME ','THOR CPU V211:')):progress.append((t,s))
for name,ls in [('votes',votes),('touch',touch),('progress',progress)]:(w/(name+'.json')).write_text(json.dumps(ls,indent=2)+'\n')
print('boot',u,'console range',lines[0][0],lines[-1][0],'touch',len(touch),'votes',len(votes),'receipts',Counter(v['cpu'] for v in votes))
for v in votes:
 print('VOTE', ' '.join(f'{k}={v[k]}' for k in ('cpu','touch_us','vote_us','busy','normal_khz','request_khz','readback','cap_khz','lmh')))
for t,s in lines:
 if re.search(r'watchdog timeout|panic\(cpu|^panic: |thermal pressure|temperature=|overtemp|battery voltage',s,re.I):print('TERMINAL/SENSOR?',t,s[:400])
print('last touch',touch[-4:])
print('last console',[(t,s[:230]) for t,s in lines[-12:]])
