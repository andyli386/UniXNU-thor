import glob, re, json, pathlib, statistics
report={}
for v in (224,225):
    path=pathlib.Path(sorted(glob.glob(f"recovery-v{v}-history-*/v{v}-*/timeline.tsv"))[-1])
    lines=path.read_text(errors="replace").splitlines()
    def records(token):
        return [line for line in lines if token in line]
    def fields(line):
        return {k:int(n) for k,n in re.findall(r'(\w+)=([0-9]+)(?=[ /]|$)',line)}
    phase=[]
    for line in records('[gpu phase] slot=0 '):
        blocks=line.split('publish ',1)[1].split('acquire ',1)
        a,b=(fields(section) for section in blocks)
        if not b.get('hw'): continue
        phase.append(dict(at_us=line.split()[0],pid=fields(line)['pid'],publish_calls=a['calls'],acquire_calls=b['calls'],gpu_calls=b['hw'],gpu_us=b['gpu_total_us']/b['hw'],queue_us=b['queue_total_us']/b['hw'],publish_us=a['total_us']/a['calls'],acquire_us=b['total_us']/b['calls'],publish_mib=a['bytes']/a['calls']/2**20,acquire_mib=b['bytes']/b['calls']/2**20))
    frames=[]
    for line in records('frames in '):
        match=re.search(r'(\d+) frames in (\d+) ms.*? (\d+) us each in the driver, after (\d+) us waiting for the GPU and, (\d+) of them, (\d+) us for the next refresh; (\d+) swaps waited',line)
        if not match: continue
        n,ms,panel,gpu,vwait,vsync,full=map(int,match.groups())
        frames.append(dict(at=line.split()[0],frames=n,ms=ms,fps=n*1000/ms,driver_us=panel,wait_gpu_us=gpu,vsync_waited=vwait,vsync_us=vsync,queue_full=full))
    late=[]
    for line in records('PONG GPU WAIT V167:'):
        f=fields(line)
        if f.get('pid')==41 and f.get('submit_us',0)>0 and f['first_poll_us']>=f['submit_us']:
            late.append(dict(fence=f['fence'],first_poll_minus_submit_us=f['first_poll_us']-f['submit_us'],request_ns=f.get('request_ns'),at=line.split()[0]))
    scan=[]
    for line in records('THOR SCANOUT V187:'):
        if 'state=sampled' in line and 'active=0x2' in line:
            e=fields(line);scan.append((e['at_us'],e['frame'],e['written']))
    pairs=[(t1-t0,n1-n0) for (t0,n0,_),(t1,n1,_) in zip(scan,scan[1:]) if t0<t1<=t0+1500000 and 0<n1-n0<200]
    panel=dict(samples=len(scan),pairs=len(pairs),sum_us=sum(t for t,n in pairs),total_edges=sum(n for t,n in pairs),hz=sum(n for t,n in pairs)*1e6/sum(t for t,n in pairs)) if pairs else None
    drivers=[line for line in lines if 'PONG SCANOUT: native CPU' in line or 'PONG SCANOUT: balanced CPU rows' in line]
    report['v'+str(v)]=dict(path=str(path.resolve()),active_windows=sorted(frames,key=lambda a:-a['fps'])[:6],gpu=phase,wait_slow_samples=len(late),late_first_poll=sorted(late,key=lambda a:-a['first_poll_minus_submit_us'])[:8],scanout_receipts=drivers,panel_counter=panel)
print(json.dumps(report,indent=2))
