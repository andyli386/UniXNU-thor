from pathlib import Path
import json,re
w=Path(__file__).resolve().parent
paths=[next(w.parent.glob('recovery-v219-history-*/v219-timeline.tsv')),next(w.parent.glob('recovery-v220-history-20261124T064808Z.*/v220-*/timeline.tsv'))]
out={}
for path in paths:
 lines=path.read_text().splitlines()
 fields=lambda line:{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
 roles=[(int(l.partition('\t')[0]),l.partition('role=')[2].split()[0],l) for l in lines if 'PONG GPU PREWARM: 64 MiB ' in l and 'role=' in l]
 alloc=[(int(l.partition('\t')[0]),fields(l)['elapsed_us']) for l in lines if 'PONG GPU MEM: alloc backboardd' in l and 'bytes=67108864 ' in l and 'status=0x0' in l]
 intervals=[]
 for end,elapsed in alloc:
    pairs=[(t,n) for t,n,_ in roles if 0<end-t<650]
    if len(pairs)==1: intervals.append((end-elapsed,end,pairs[0][1],elapsed))
 gaps=[]
 for l in lines:
    if 'PONG TOUCH FRAME GAP:' not in l:continue
    f=fields(l)
    a,b,c,d=(f[k] for k in ['touch_us','enqueue_us','ready_us','done_us'])
    if not a<=b<=c<=d:continue
    gaps.append(dict(swap=f['swap'],touch=a,enqueue=b,before_enqueue_us=b-a,enqueue_to_ready_us=c-b,ready_to_done_us=d-c,overlap_full_allocs=[iv for iv in intervals if max(a,iv[0])<min(b,iv[1])],role_receipts_during_gap=[(t,n) for t,n,_ in roles if a<=t<=b]))
 out[path.parent.name]=dict(path=str(path),timed_role_allocs=intervals,roles=[(t,n)for t,n,_ in roles],frame_gaps=gaps)
 for g in gaps:
    if 45000<=g['before_enqueue_us']<=75000:print(g)
 print('gap count',len(gaps),'timed roles',len(intervals),'overlap number',sum(bool(g['overlap_full_allocs']) for g in gaps))
(w/'timeline-replay.json').write_text(json.dumps(out,indent=2)+'\n')
