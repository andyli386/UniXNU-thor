from pathlib import Path
import re, json, statistics
from collections import Counter
p=Path(__file__).resolve().parent
trace=next((p.parent/'recovery-v221-history-20261124T075221Z.ao72MT').rglob('timeline.tsv'))
rows=[]
for line in trace.read_text(errors='replace').splitlines():
    if '\t' not in line: continue
    time,line=line.split('\t',1)
    if time.isdigit(): rows.append((int(time),line))
def stats(a):
    a=sorted(a)
    if not a:return None
    return dict(n=len(a),p50=statistics.median(a),p90=a[(9*len(a)-1)//10],max=a[-1])
result={'source':str(trace),'clock':'all durations microseconds'}
for who in ['Weather','Shortcuts']:
    matches=[(t,m.group(1)=='1') for t,line in rows if (m:=re.search(r'THOR APP ROLE V205: .*foreground=(\d) name='+who+r'$', line))]
    start=next(t for t,state in matches if state)
    end=next(t for t,state in matches if not state and t>start)
    frames=[];acq=[]
    for t,line in rows:
        if t<start or t>end:continue
        if 'PONG TOUCH FRAME:' in line:
            pairs=dict((k,int(v)) for k,v in re.findall(r'(swap|enqueue_us|ready_us|start_us|done_us)=(\d+)',line))
            if len(pairs)==5:frames.append(pairs)
        if 'PONG GPU WAIT V167: pid=41' in line and 'status=0x0' in line and (m:=re.search(r'acquire_us=(\d+)/(\d+)',line)):
            a,b=map(int,m.groups())
            if 0<a<=b:acq.append(b-a)
    intervals=[curr['done_us']-prev['done_us'] for prev,curr in zip(frames,frames[1:]) if curr['swap']==prev['swap']+1 and curr['done_us']>prev['done_us']]
    result[who]=dict(foreground_us=[start,end],ready_minus_enqueued=stats([f['ready_us']-f['enqueue_us'] for f in frames]),done_minus_start=stats([f['done_us']-f['start_us'] for f in frames]),consecutive_presented_same_run=stats(intervals),compositor_logged_slow_wait_acquire=stats(acq))
phase=[m for _,r in rows if (m:=re.search(r'\[gpu phase\] slot=0 pid=41 publish calls=(\d+) maps=\d+ bytes=(\d+) total_us=(\d+) max_us=\d+ acquire calls=(\d+) maps=\d+ bytes=(\d+) total_us=(\d+) max_us=\d+ hw=(\d+) missing=(\d+) queue_total_us=(\d+) queue_max_us=\d+ gpu_total_us=(\d+)',r))]
result['last1024']=dict(zip(['publish_n','publish_bytes','publish_us','acquire_n','acquire_bytes','acquire_us','hw_n','hw_missing','hw_queue_us','gpu_exec_us'],map(int,phase[-1].groups())))
result['large_import_logs']={label:dict(Counter(re.search(r'bytes=(\d+)',r).group(1) for _,r in rows if marker in r)) for label,marker in [('map','PONG GPU LARGE IMPORT:'),('enroll','PONG GPU FULLSCREEN ENROLL:')]}
result['capture_limits']='Touch trace accepts selected bursts; consecutive swap deltas use only adjacent IDs wholly inside each foreground interval. Wait trace is latency-selected. Large-import logs have per-size and phase caps. Phase aggregate covers the last 1024 commands.'
(p/'physical-v221.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
