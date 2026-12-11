"""Scope changing-frame intervals to an upward bottom-edge system switcher gesture and its Home window."""
from pathlib import Path
import sys,json,collections,statistics,bisect,contextlib,io
with contextlib.redirect_stdout(io.StringIO()):
 exec(Path('v213-return-work/return-v212.py').read_text())
def times(keyword):
 return sorted(set(round(float(l.split('\t')[0])*1e6) for l in Path('v213-return-work/events.txt').read_text().splitlines() if '\t5\t' in l and keyword in l))
def subset(vals,low,high):return vals[bisect.bisect_left(vals,low):bisect.bisect_right(vals,high)]
gestures=times('eventLabel: SBFluidSwitcherGesture; display: Main; source: SystemGesture')
home=times('Window hidden: <SBMainSwitcherWindow')
begins=sorted(row[1][0] for row in edges.values() if 1 in row)
points={};wins={}
for contact,down,up,name,t in events:
 gesture=subset(gestures,down-5000,up+170000);home_window=subset(home,up-5000,t+300000)
 if not gesture or not home_window:continue
 g=min(gesture);h=min(home_window)
 if subset(begins,up+1,h-1):continue
 pairs=[]
 for s,f in frames.items():
  last=frames.get(s-1)
  if not last or not(g<=last[0]<f[0]<=h) or f[4]==last[4]:continue
  q=(s,name,contact,round((f[0]-up)/1000,2),round((f[0]-last[0])/1000,2),round((f[1]-last[0])/1000,2),round((f[2]-f[1])/1000,2),round((f[0]-f[2])/1000,2))
  assert s not in points
  points[s]=q;pairs.append(q)
 wins[contact]=[name,down,g,up,h,len(pairs)]
print('gesture+home+unique touch',len(wins),'observed with changing contiguous swap samples',sum(bool(r[-1]) for r in wins.values()),'changing intervals',len(points))
rows=sorted(points.values(),key=lambda x:-x[4])
b=[q for q in rows if 40<=q[4]<90]; print('40-90 ms changing intervals',len(b),'contacts',len({q[2] for q in b}),'largest_pre_enqueue',sum(q[5]>q[6] and q[5]>q[7] for q in b),'largest_ready',sum(q[6]>q[5] and q[6]>q[7] for q in b),'writeback_ms min,median,max',[fun(q[7] for q in b) for fun in (min,statistics.median,max)] if b else [])
print('55ish examples',[(r,wins[r[2]][1:5]) for r in b if (r[1] in ('Photos','Reminders','Preferences'))][:12])
print('all worst',rows[:10])
print('frame statistics',[(k,len([r for r in rows if r[4]>=k])) for k in (8.33,16.67,25,40,50,80,100)])
print('bounded raw intervals')
for r in b[:4]:
 s,_,_,_,d,pre,ready,copy=r;last=frames[s-1];cur=frames[s]; print(r)
 for t,l in lines:
  if last[0]<=t<=cur[0] and l.startswith(('PONG GPU WAIT','PONG GPU MEM','[gpu waiter]','THOR GPU V183','THOR RENDER','THOR GPU CACHE')):print(t,l[:400])
Path('v213-return-work/window-results.json').write_text(json.dumps({'uuid':uid,'windows':wins,'samples':rows},indent=2)+'\n')
