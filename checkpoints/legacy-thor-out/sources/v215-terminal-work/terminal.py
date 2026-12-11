"""Locate last observable actions in a selected capture; digest/check UUID before assigning timelines."""
from pathlib import Path
import runpy,json,sys,re,collections
root=Path(sys.argv[1]);manifest=json.loads((root/'manifest.json').read_text());target=manifest['volumes']['Data']['app_diagnostics_darwin_boot']
w=Path(__file__).resolve().parent; common=runpy.run_path('v206-cadence/console-clock.py');core=common['common']
lines,latest,successors=common['console'](root,core['records_for'](root),target)
assert set(latest.values())=={target} and not successors,(latest,successors)
def timeline(name, events):
 print(name, 'n', len(events),'first/last', (events[0][0],events[-1][0]) if events else None)
 for t,text in events[-8:]:print(f'{t/1e6:11.6f}',text[:365])
buckets=collections.defaultdict(list)
for t,l in lines:
 f=core['fields'](l)
 for cat,test in dict(role='THOR APP ROLE V205:' in l,edge='Pong Touch: edge ' in l,scan='THOR SCANOUT V187:' in l,frames=l.startswith(('PONG TOUCH FRAME:','PONG TOUCH FRAME GAP:')), gpu=l.startswith('THOR GPU V183:'),freeze=any(s in l.lower() for s in ('not responding','hang detect','panic(cpu','watchdog timeout','exceeded','killed','gpu fault'))).items():
  if test:buckets[cat].append((t,l))
for cat in ('role','edge','scan','frames','gpu','freeze'):timeline(cat,buckets[cat])
timeline('console',lines)
j=json.loads((root/'freeze-evidence.json').read_text())
for role in ('SpringBoard','backboardd','runningboardd'):
 ev=[]
 for e in j['events']:
  if e['boot']!=target or e['role']!=role:continue
  f=core['fields'](e['line'])
  n=f.get('sample_us') or f.get('event_us') or '0'
  ev.append((int(n),e['line']))
 timeline('journal sample '+role,sorted(set(ev)))
 stamps=[]
 for path,record in j['files'].items():
  record=record.get('snapshot',{})
  if record.get('role')==role and record.get('boot')==target and record.get('state')=='complete':
   stamps.append((record.get('sample_us',record['event']),path))
 timeline('stack header/sample '+role,sorted(stamps))
traces=collections.defaultdict(list);marked=collections.defaultdict(list)
for l in (w/'records.tsv').open():
 part=l.rstrip('\n').split('\t',5)
 if len(part)!=6:continue
 t=round(float(part[0])*1e6);pid=part[1];msg=part[-1]
 traces[pid].append((t,msg))
 if pid!='5':continue
 if 'phase: Began' in msg and 'responder: <SBIconView:' in msg and (m:=re.search(r'nodeID: ([^;>]+)',msg)):
  marked['icon pressed'].append((t,m[1]))
 if 'eventLabel: SBFluidSwitcherGesture; display: Main; source: SystemGesture' in msg:
  marked['system edge gesture'].append((t,msg))
 if msg=='AppToHome-Animating' or 'Window hidden: <SBMainSwitcherWindow' in msg:
  marked['return'].append((t,msg))
 if 'activationPolicyForParticipantsBelow' in msg and 'com.apple.' in msg:
  bundles=sorted(set(re.findall(r'com\.apple\.[-\w.]+',msg)))
  if bundles:marked['transition participants'].append((t,','.join(bundles)))
 if 'podcast' in msg.lower():marked['podcasts'].append((t,msg))
for k in ('icon pressed','system edge gesture','return','transition participants','podcasts'):timeline(k,sorted(set(marked[k])))
for pid,rows in traces.items():timeline('unified pid '+pid,sorted(set(rows)))
print('last visible kernel and trace timestamps are observation boundaries, not a device freeze time')
