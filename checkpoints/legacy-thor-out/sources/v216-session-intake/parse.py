from pathlib import Path
from collections import Counter,defaultdict
import json,re,runpy,sys
p=Path(__file__).resolve().parent; out=p.parent
cap=Path(sys.argv[1]); assert (cap/'capture.status').read_text().strip()=='0'
manifest=json.loads((cap/'manifest.json').read_text()); data=manifest['volumes']['Data'];boot=data['app_diagnostics_darwin_boot']
ck=runpy.run_path(str(out/'v206-cadence/console-clock.py'));com=ck['common'];rows=com['records_for'](cap)
c,latest,later=ck['console'](cap,rows,boot)
assert len(latest)==2 and set(latest.values())=={boot} and not later
(p/'console.tsv').write_text(''.join(f"{t}\t{l}\n" for t,l in c));(p/'boot.txt').write_text(boot)
fr=runpy.run_path(str(out/'v210-app-stall/freeze-evidence.py'))['report'](cap,boot)
(p/'freeze.json').write_text(json.dumps(fr,indent=1));events=fr['events']
print('boot, times',boot,len(c),c[0][0],c[-1][0])
categories={'touch':'Pong Touch: edge ','scan':'THOR SCANOUT','gpu':'THOR GPU V183: owner=backboardd','fb':'PONG FB V181 WATCH','copy':'PONG TOUCH FRAME:','role':'THOR APP ROLE','exec':'THOR TARGET EXEC','fault':'GPU FAULT','sched':'PONG LAUNCH SCHED:','producer':'PONG GPU PRODUCER','aggregate':'PONG FRAME READY','gap':'PONG TOUCH FRAME GAP:','panic':r'panic\(cpu|watchdog timeout|^panic:','pod':'Podcasts'}
for name,pattern in categories.items():
 matched=[(t,l) for t,l in c if re.search(pattern,l,re.I)]
 print(name,len(matched),str(matched[-1:])[:390])
st=[]
for path,a in fr['files'].items():
 m=a.get('snapshot',{})
 if m.get('boot')!=boot: continue
 st.append((m['event'],m['role'],m['reason'],m['state'],m['thread_rows'],path,m.get('sample_us',0)))
print('snaps',len(st),'journal',len(events))
with (p/'stack-index.txt').open('w') as f:
 for h in sorted(st):print(*h,file=f,sep='\t')
with (p/'journal.tsv').open('w') as f:
 for q in sorted(events,key=lambda e:(int(com['fields'](e['line']).get('sample_us',com['fields'](e['line']).get('event_us',0))),e['seq'])):print(q['line'],file=f)
