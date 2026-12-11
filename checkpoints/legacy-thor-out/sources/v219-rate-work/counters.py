"""Summarize confirmed physical scanning and presented-buffer progress in identical windows."""
from pathlib import Path
import collections,json,re,statistics
root=Path(__file__).resolve().parent
base=root.parent
def parse_console(path):
    scans=[];touch=[];done={}
    for row in path.read_text().splitlines():
        clock,line=row.split('\t',1)
        fields=dict(re.findall(r'(\w+)=([^ ]+)',line))
        if line.startswith('THOR SCANOUT V187:'):
            scans.append((int(fields['at_us']),int(fields['written']),int(fields['frame']),fields['state']))
        if 'Pong Touch: edge' in line and fields.get('sent')=='1':
            touch.append((int(fields['event_us']),int(fields['contact']),int(fields['type'])))
        if line.startswith(('PONG TOUCH FRAME:','PONG TOUCH FRAME GAP:')):
            done[int(fields['done_us'])]=int(fields['swap'])
    return scans,touch,done

def intervals(scans,touch):
    all_pairs=[];near=[];dpu=[]
    for start,end in zip(scans,scans[1:]):
        dt=end[0]-start[0]
        inc=end[1]-start[1]
        if not 400000<=dt<=610000 or not 0<=inc<=90:continue
        physical=end[2]-start[2] if start[3]==end[3]=='sampled' and 40<=end[2]-start[2]<=85 else None
        row=(dt,inc,physical)
        all_pairs.append(row)
        if physical is not None:dpu.append(row)
        if any(start[0]-100000<=t<=end[0] for t,*_ in touch):near.append(row)
    def rate(rows):
        dur=sum(r[0] for r in rows)*1e-6
        if not dur:return None
        per_second=[r[1]*1e6/r[0] for r in rows]
        writes=sum(r[1] for r in rows)
        physically=[r for r in rows if r[2] is not None]
        dpu_dur=sum(r[0] for r in physically)*1e-6
        return dict(windows=len(rows),duration_s=dur,writes=writes,writes_s=writes/dur,median_writes_s=statistics.median(per_second),measured_windows=len(physically),panel_hz=sum(r[2] for r in physically)/dpu_dur if dpu_dur else None)
    return dict(near=rate(near),dpu=rate(dpu))

p=base/'v217-gpu-work'/'console.tsv'
paths={'v214':base/'v215-perf-work/v214/console.tsv','v215':base/'v216-perf-work/v215/console.tsv','v216':p,'v217':base/'v218-rate-work/console.tsv','v218':root/'console.tsv'}
compare={k:intervals(*parse_console(p)[:2]) for k,p in paths.items()}
scans,touches,done=parse_console(paths['v218'])
records=sorted(set(done.items())|{(t,w) for t,w,frame,mode in scans})
sb=(root/'v218/sb.tsv').read_text().splitlines()
gestures={}
starts=[];stops=[]
for row in sb:
    clock,pid,category,tid,fmt,msg=row.split('\t',5)
    if pid!='5':continue
    t=round(float(clock)*1e6)
    if msg.endswith('updatePanGesture starting to drag | SBIconScrollView'):starts.append(t)
    if msg.endswith('Deceleration stopped | SBIconScrollView'):stops.append(t)
for drag in starts:
    stop=next((s for s in stops if s>drag),None)
    contact=max((t for t,c,k in touches if k==1 and drag-150000<=t<=drag),default=None)
    if not contact or not stop or stop-drag>1300000:continue
    points=[p for p in records if contact<=p[0]<=stop]
    if len(points)<2:continue
    a,b=points[0],points[-1]
    gestures[drag]=dict(contact_us=contact,stop_us=stop,first=a,last=b,observed_writes_s=(b[1]-a[1])*1e6/(b[0]-a[0]))
wins=json.loads((root/'v218/return-windows.json').read_bytes())
covered={}
for ident,(app,down,gesture,up,hidden,samples) in wins['windows'].items():
    inside=[s for s in scans if gesture<=s[0]<=hidden]
    if len(inside)<2:continue
    a,b=inside[0],inside[-1];dt=b[0]-a[0]
    covered[ident]=dict(app=app,start_us=a[0],end_us=b[0],writes=b[1]-a[1],scan_delta=b[2]-a[2] if a[3]==b[3]=='sampled' else None,writes_s=(b[1]-a[1])*1e6/dt)
out=dict(comparison=compare,confirmed_returns=covered,confirmed_icon_scroll=gestures)
(root/'counters.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(compare,indent=1))
