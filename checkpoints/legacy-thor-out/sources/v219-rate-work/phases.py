"""Join one icon, named layout, transition UUID and the first physical swap after release."""
from pathlib import Path
import csv,collections,statistics,re
p=Path(__file__).parent/'v218'
def fields(s):return dict(re.findall(r'(\w+)=([^\s]+)',s))
def ms(a,b):return round((a-b)/1000,3) if a is not None and b is not None else None
phase=collections.defaultdict(dict)
for line in (p/'sb.tsv').read_text().splitlines():
    stamp,pid,kind,tid,fmt,msg=line.split('\t',5)
    if pid!='5' or fmt!='52e78bc5' or 'fromEnvironmentMode: home-screen; toEnvironmentMode: application;' not in msg:continue
    ident=re.search(r'transitionID: ([0-9A-F-]+); phase: (Prepare|Animate);',msg)
    app=re.search(r'toAppLayout: <SBAppLayout: [^;]+; primary: ([\w.]+):default;',msg)
    if not ident or not app:continue
    key=(app[1],ident[1])
    at=round(float(stamp)*1e6)
    assert ident[2] not in phase[key] or phase[key][ident[2]]==at
    phase[key][ident[2]]=at
frames={}; gaps={}; edges=set()
for line in (p/'console.tsv').read_text().splitlines():
    t,msg=line.split('\t',1);f=fields(msg)
    if msg.startswith('PONG TOUCH FRAME:'):
        n=int(f['swap']);frames[n]=(int(f['enqueue_us']),int(f['ready_us']),int(f['done_us']),int(f['touch_us']),f['fp'])
    if msg.startswith('PONG TOUCH FRAME GAP:'):gaps[int(f['swap'])]=int(f['previous_us'])
    if 'Pong Touch: edge' in msg and f.get('type')=='1' and f.get('sent')=='1':edges.add(int(f['event_us']))
rows=[]
for d in csv.DictReader((p/'align.csv').open()):
    if float(d['move'])>=2000:continue
    down=round(float(d['t'])*1e6);up=down+round(float(d['dwell'])*1000);app=d['bundle']
    next_down=min((t for t in edges if t>up),default=up+1000000)
    phases=[(ident,x) for (a,ident),x in phase.items() if a==app and 'Prepare' in x and 'Animate' in x and up<=x['Prepare']<=x['Animate']<min(up+1000000,next_down)]
    if len(phases)!=1:continue
    ident,x=phases[0]; matched=[]
    for n,(en,ready,done,touch,fp) in frames.items():
        prev=frames[n-1][2] if n-1 in frames else gaps.get(n)
        if prev is not None and prev<=up<=done<next_down and touch==up:matched.append((n,en,ready,done))
    assert len(matched)<2
    n,en,ready,done=matched[0] if matched else (None,None,None,None)
    rows.append(dict(bundle=app,transition=ident,down=down,up=up,prepare=x['Prepare'],animate=x['Animate'],up_prepare_ms=ms(x['Prepare'],up),up_animate_ms=ms(x['Animate'],up),prepare_animate_ms=ms(x['Animate'],x['Prepare']),swap=n,enqueued=en,ready=ready,done=done,up_enqueue_ms=ms(en,up),up_write_ms=ms(done,up),animate_enqueue_ms=ms(en,x['Animate']),ready_wait_ms=ms(ready,en),write_ms=ms(done,ready)))
if not rows:
 print('No unambiguous matching phase pairs');raise SystemExit(0)
with (p/'named-physical.csv').open('w') as out:
    w=csv.DictWriter(out,rows[0].keys());w.writeheader();w.writerows(rows)
print('matched prepare+animate for same originating icon, destination bundle, uuid',len(rows))
for k in ('up_prepare_ms','prepare_animate_ms','up_animate_ms','up_write_ms'):
 a=[q[k] for q in rows if q[k] is not None]
 print(k,len(a), (min(a),statistics.median(a),max(a)) if a else '')
for q in rows:
 if q['up_write_ms'] is not None: print(q['bundle'],q['swap'],'release→animate/next enqueue/ready wait/write ms',q['up_animate_ms'],q['up_enqueue_ms'],q['ready_wait_ms'],q['write_ms'])
