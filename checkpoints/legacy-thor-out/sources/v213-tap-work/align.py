from pathlib import Path
from collections import Counter
from statistics import median,quantiles
import re,json,csv
p=Path(__file__).resolve().parent
def fields(s):return dict(re.findall(r'(\w+)=([^\s]+)',s))
c=[]; ev=[]
for line in (p/'console.tsv').read_text().splitlines():
 t,msg=line.split('\t',1);c.append((int(t),msg,fields(msg)))
for line in (p/'events.tsv').read_text().splitlines():
 t,pid,_,_,fmt,s=line.split('\t',5)
 ev.append((round(float(t)*1e6),int(pid),fmt,s))
ev.sort()
edge=sorted((int(z['event_us']),{k:int(z[k]) for k in ('contact','finger','type','queue_max_us','dispatch_max_us','max_dx','max_dy')}) for _,m,z in c if 'Pong Touch: edge ' in m and z.get('sent')=='1' and z.get('type') in ('1','3'))
fg=sorted((int(z['at_us']),z['name']) for _,m,z in c if 'THOR APP ROLE' in m and z.get('foreground')=='1' and z.get('name')!='SpringBoard')
fr={};gap={}
for _,m,z in c:
 if m.startswith(('PONG TOUCH FRAME:','PONG TOUCH FRAME GAP:')):
  row={k:int(z[k]) for k in ('touch_us','enqueue_us','done_us','swap','ready_us')}
  if 'previous_us' in z:gap[row['swap']]=int(z['previous_us'])
  fr[row['swap']]=row
def phase(t,before,after):
 if not t:return None
 for n,z in sorted(fr.items()):
  prev=fr.get(n-1,{}).get('done_us',gap.get(n))
  if prev is not None and prev<=t<=z['done_us'] and before<=z['done_us']<=after:return z
def diff(a,b):
 return round((a-b)/1e3,3) if a and b else None
def on(t,r):return [x for x in r if x[0]>=t]
rows=[]
for sb,_,fmt,s in ev:
 if fmt!='520fc335' or 'phase: Began' not in s or 'responder: <SBIconView:' not in s or 'nodeID: ' not in s:continue
 bundle=re.search(r'nodeID: ([^;>]+)',s)[1]
 ui=round(float(re.search(r'timestamp: ([\d.]+)',s)[1])*1e6)
 ds=sorted((abs(t-ui),t,z) for t,z in edge if z['type']==1 and abs(t-ui)<=1100)
 if len(ds)!=1:continue
 _,d,z=ds[0]
 ups=[(t,q) for t,q in edge if d<t<d+1e6 and q['contact']==z['contact'] and q['finger']==z['finger'] and q['type']==3]
 if len(ups)!=1:continue
 u,up=ups[0]
 # First declaration of system animation with the matching bundle named as a participant.
 sw=next((t for t,pid,fmt,msg in ev if u<=t<u+1e6 and pid==5 and fmt=='ad6fba0' and 'activationPolicyForParticipantsBelow' in msg and bundle+' |' in msg),None)
 f=next(((t,name) for t,name in fg if u<=t<u+1e6), (None,None))
 bkd=next((t for t,pid,fmt,msg in ev if d<=t<=sb and fmt=='e1e55' and 'BKTouchDestination' in msg),None)
 if not sw:f=(None,None)
 fa=phase(d,d,d+1e6);fb=phase(u,u,u+1e6)
 rows.append(dict(t=d/1e6,bundle=bundle,role=f[1],move=max(up['max_dx'],up['max_dy']),dwell=diff(u,d),down_sb=diff(sb,d),up_switch=diff(sw,u),down_switch=diff(sw,d),up_role=diff(f[0],u),
    down_enqueue=diff(fa['enqueue_us'],d) if fa else None,down_write=diff(fa['done_us'],d) if fa else None,
    up_enqueue=diff(fb['enqueue_us'],u) if fb else None,up_write=diff(fb['done_us'],u) if fb else None,
    up_ready=diff(fb['ready_us'],fb['enqueue_us']) if fb else None,up_copy=diff(fb['done_us'],fb['ready_us']) if fb else None,down_q=z['queue_max_us']/1000,up_q=up['queue_max_us']/1000))
with (p/'align.csv').open('w') as out:
 w=csv.DictWriter(out,rows[0].keys());w.writeheader();w.writerows(rows)
for title,data in [('all',rows),('confirmed switch / travel <2000',[q for q in rows if q['up_switch'] and q['move']<2000])]:
 print(title,len(data))
 for k in ('dwell','down_q','up_q','down_sb','up_switch','down_switch','up_role','down_enqueue','down_write','up_enqueue','up_write','up_ready','up_copy'):
  f=sorted(x[k] for x in data if x[k] is not None)
  if f:print(k,len(f),*(round(v,2) for v in (min(f),median(f),f[(len(f)-1)*95//100],max(f))))
