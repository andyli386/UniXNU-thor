from pathlib import Path
import runpy,re,collections,json,statistics,math
p=Path(__file__).resolve().parent
c=runpy.run_path(str(p/'console-summary.py'))
lines=c['lines']; out={}
wins=[]; receipts=[]; writes={}; phases=[]
for t,body in lines:
    d=c['reader']['common']['fields'](body)
    if body.startswith('PONG FRAME READY:'):
        w={k:int(d[k]) for k in ('desktop','writer_waited','not_ready')}
        if w['desktop']<=0:continue
        w['t']=t
        for key in ('queued','surface_lock','writer_release','resume','refresh','panel'):
            a,b=d[key].split('/');w[key]=int(a);w[key+'_max']=int(b)
        wins.append(w)
    elif body.startswith('PONG GPU COLOR:') and d.get('linear')=='1':
        receipts.append((t,int(d['swap']),int(d['purple'])))
    elif body.startswith('PONG TOUCH FRAME:'):
        r={k:int(d[k],0) for k in ('swap','enqueue_us','ready_us','start_us','done_us','samples')};writes[r['swap'],r['done_us']]=r
    elif body.startswith('[gpu phase]') and d.get('slot')=='0':
        m=re.search(r'publish calls=(\d+) maps=(\d+) bytes=(\d+) total_us=(\d+) max_us=(\d+) acquire calls=(\d+) maps=(\d+) bytes=(\d+) total_us=(\d+) max_us=(\d+) hw=(\d+) missing=(\d+) queue_total_us=(\d+) queue_max_us=(\d+) gpu_total_us=(\d+) gpu_max_us=(\d+)',body)
        if m:phases.append(list(map(int,m.groups())))
n=sum(w['desktop'] for w in wins)
assert n and len(receipts)==20
allcounts={k:sum(w[k] for w in wins) for k in ('desktop','writer_waited','not_ready')}
aggregate={k:round(sum(w[k]*w['desktop'] for w in wins)/n,2) for k in ('queued','surface_lock','writer_release','resume','refresh','panel')}
out['window_counts']=dict(windows=len(wins),**allcounts)
out['weighted_mean_us_truncated_per_window']=aggregate
out['max_us_per_stage']={k:max(w[k+'_max'] for w in wins) for k in aggregate}
last=receipts[-1]; exact=[r for r in writes.values() if r['samples']==253 and r['enqueue_us']>last[0]]
out['color']={'first8_plus12_valid_reports':len(receipts),'last_report_time_us':last[0],'last_report_swap':last[1],'later_already_evidenced_exact_native_frames':len(exact),'preventable_scatter_probes_lower_bound':len(exact)*16}
out['cache']={}
if phases:
    pc,pm,pb,pt,px,ac,am,ab,at,ax,hw,miss,qt,qx,gt,gx=phases[-1]
    out['cache']={'latest_publish_calls':pc,'acquire_calls':ac,'MiB_per_publish':round(pb/(1024**2*pc),2),'mean_publish_us':round(pt/pc,2),'mean_acquire_us':round(at/ac,2),'mean_execution_us':round(gt/hw,2),'mean_gpu_queue_us':round(qt/hw,2),'hardware_samples':hw,'missing':miss}
print(json.dumps(out,indent=2))
