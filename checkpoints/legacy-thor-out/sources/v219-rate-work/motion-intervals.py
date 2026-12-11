from pathlib import Path
import collections,json,re,statistics,math
p=Path(__file__).resolve().parent
for version,root in (('v217',p.parent/'v218-rate-work'),('v218',p)):
 c=json.loads((root/'counters.json').read_bytes())
 contact=c['confirmed_icon_scroll'];rows=[];fr={};gap={};agg=[]
 for line in (root/'console.tsv').read_text().splitlines():
  ts,msg=line.split('\t',1);f=dict(re.findall(r'(\w+)=([^ ]+)',msg))
  if msg.startswith('PONG TOUCH FRAME:'):fr[int(f['swap'])]=(int(f['done_us']),int(f['enqueue_us']),int(f['ready_us']),f['fp'])
  if msg.startswith('PONG TOUCH FRAME GAP:'):gap[int(f['swap'])]=(int(f['previous_us']),int(f['done_us']))
 for drag,w in contact.items():
  cand=[]
  for swap,(done,queued,ready,fp) in fr.items():
   if swap-1 not in fr:continue
   prev,_,_,last=fr[swap-1]
   if int(drag)<=prev<done<=w['stop_us'] and fp!=last:
    cand.append(dict(swap=swap,drag=int(drag),stop=w['stop_us'],prev=prev,done=done,ready=ready,queued=queued,dt=round((done-prev)/1000,3),pre=round((queued-prev)/1000,3),wait=round((ready-queued)/1000,3),copy=round((done-ready)/1000,3)))
  rows.extend(cand)
 unique={r['swap']:r for r in rows};assert len(unique)==len(rows)
 rows=sorted(rows,key=lambda x:-x['dt'])
 print(version,'swipes',len(contact),'contiguous-changing',len(rows),'gestures-covered',len(set(r['drag'] for r in rows)))
 for k in ['dt','pre','wait','copy']:
  vals=sorted(r[k] for r in rows)
  if vals:print(k,len(vals),statistics.median(vals),vals[math.ceil(len(vals)*.95)-1],max(vals))
 print('top',[(r['swap'],r['dt'],r['pre'],r['wait'],r['copy']) for r in rows[:6]])
 (p/(version+'-scroll-intervals.json')).write_text(json.dumps(rows,indent=2)+'\n')
