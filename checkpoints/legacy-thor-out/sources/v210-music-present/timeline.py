from pathlib import Path
import runpy,sys,json,statistics,collections
p=Path(__file__).resolve().parent.parent
cap=Path(sys.argv[1]);uid=sys.argv[2]; clock=runpy.run_path(str(p/'v206-cadence/console-clock.py')); c=clock['common']
lines,boots,later=clock['console'](cap,c['records_for'](cap),uid);assert boots and set(boots.values())=={uid} and not later
foc=[];sc=[]; gpu=[];copy=[];touch=[];launch=[]
for t,l in lines:
 f=c['fields'](l)
 if 'THOR APP ROLE V205:' in l:foc.append((int(f['at_us']),f['pid'],f['foreground'],f['name']))
 if l.startswith('PONG LAUNCH SCHED ARMED:'):launch.append((t,l))
 if 'THOR SCANOUT V187:' in l and f.get('state')=='sampled':sc.append((int(f['at_us']),*[int(f[k]) for k in ('frame','written','enqueued','swap')]))
 if 'THOR GPU V183: owner=backboardd' in l:gpu.append((t,l))
 if l.startswith(('PONG TOUCH FRAME:','PONG TOUCH FRAME GAP:')):copy.append((int(f['done_us']),l))
 if 'Pong Touch: edge ' in l and 'event_us' in f:touch.append((int(f['event_us']),l))
print('range',lines[0][0],lines[-1][0],'lines',len(lines),'scan windows',len(sc))
print('focus',foc[-20:],'launch',launch[-7:]);print('scan tail',sc[-16:]);print('gpu tail',gpu[-3:]);print('copy tail',copy[-3:]);print('touch tail',touch[-3:]);print('tail',lines[-8:])
evidence=json.loads((cap/'freeze-evidence.json').read_text())
for r in ('SpringBoard','backboardd','runningboardd'):
 ev=[q for q in evidence['events'] if q['boot']==uid and q['role']==r]
 print(r,'last',[(q['seq'],q['line']) for q in ev[-10:]])
