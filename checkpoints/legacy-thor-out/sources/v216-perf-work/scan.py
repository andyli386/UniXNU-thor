"""Compare the same counters and gesture conditions in two validated boot logs."""
import json, re, statistics, sys
from pathlib import Path

def fields(line):
 return dict(re.findall(r'([a-z_]+)=([^\s]+)', line))

def summary(nums):
 if not nums:return None
 vals=sorted(nums)
 return dict(n=len(vals),min=round(vals[0],2),q25=round(vals[(len(vals)-1)//4],2),median=round(statistics.median(vals),2),q75=round(vals[(len(vals)-1)*3//4],2),max=round(vals[-1],2))

def decode(path):
 marks=[];roles=[];touches=[];scan=[];ready=[];changed=[];lastframe=None
 for row in Path(path).read_text().splitlines():
  clock,line=row.split('\t',1); t=int(clock);f=fields(line)
  if 'THOR APP ROLE V205:' in line:
   roles.append(dict(t=int(f['at_us']),fg=int(f['foreground']),pid=int(f['pid']),app=f['name']))
  if 'Pong Touch: edge' in line and f.get('sent')=='1':
   touches.append((int(f['event_us']),int(f['type']),int(f['contact']),int(f['x']),int(f['y'])))
  if 'THOR SCANOUT V187:' in line and f['state']=='sampled' and f.get('active','0')!='0':
   scan.append((int(f['at_us']),int(f['frame']),int(f['written']),int(f['touch_us'])))
  if line.startswith('PONG FRAME READY:'):
   ready.append(dict(t=t,n=int(f['desktop']),wait=int(f['writer_waited']),writer=f['writer_release'],panel=f['panel']))
  if line.startswith('PONG TOUCH FRAME:'):
   fr=(int(f['done_us']),int(f['swap']),f['fp'],int(f['enqueue_us']),int(f['ready_us']),int(f['start_us']))
   if lastframe and fr[1]==lastframe[1]+1 and fr[2]!=lastframe[2] and fr[0]>lastframe[0]:
    changed.append((lastframe[0],fr[0], (fr[0]-lastframe[0])/1000,(fr[3]-lastframe[0])/1000,(fr[4]-fr[3])/1000,(fr[0]-fr[4])/1000))
   lastframe=fr
 intervals=[]
 for a,b in zip(scan,scan[1:]):
  t,frame,wr,touch=a; u,end,done,tou=b
  if not 400_000<=u-t<=610_000 or not 40<=end-frame<=85 or not 0<=done-wr<=90:continue
  edge=any(t-100_000<=ev<=u for ev,*other in touches)
  intervals.append(dict(start=t,end=u,frames=end-frame,writes=done-wr,window=(u-t),touch=edge))
 def rates(xs):
  dt=sum(i['window'] for i in xs)/1e6
  return dict(n=len(xs),writes=sum(i['writes'] for i in xs),time_s=round(dt,3),panel_hz=round(sum(i['frames'] for i in xs)/dt,2) if dt else None,
   writes_per_s=round(sum(i['writes'] for i in xs)/dt,2) if dt else None,per_window=summary([i['writes']*1e6/i['window'] for i in xs]))
 # Count background evidence per previously observed foreground of the same PID, never infer Home from it.
 active={};pairs=[]
 for r in sorted(roles,key=lambda r:r['t']):
  pid=r['pid']
  if r['fg']:active[pid]=r
  elif pid in active:
   fg=active.pop(pid); pairs.append(dict(app=r['app'],pid=pid,fg=fg['t'],bg=r['t']))
 return dict(intervals=intervals,roles=roles,pairs=pairs,frame_windows=ready,all=rates(intervals),edge_near=rates([i for i in intervals if i['touch']]),
  changing_intervals=summary([r[2] for r in changed]),changed_edges_within_windows=summary([r[2] for r in changed if any(r[0]-400000<ev<r[1]+100000 for ev,*_ in touches)]),last_touch=touches[-1] if touches else None)
if __name__=='__main__':
 print(json.dumps(decode(sys.argv[1]),indent=2))
