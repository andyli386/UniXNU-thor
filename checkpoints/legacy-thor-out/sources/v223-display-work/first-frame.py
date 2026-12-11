from pathlib import Path
import json, re, statistics
p=Path(__file__).resolve().parent
navigation=json.loads((p.parent/'v223-settings-work/v222-navigation.json').read_text())
trace=next(p.parent.glob('recovery-v222-history-*/v222-'+navigation['boot']+'/timeline.tsv'))
frames=[]
for line in trace.read_text(errors='replace').splitlines():
    if 'PONG TOUCH FRAME: ' not in line: continue
    r={k:int(v) for k,v in re.findall(r'(swap|touch_us|enqueue_us|ready_us|start_us|done_us)=(\d+)',line)}
    fp=re.search(r'fp=([0-9a-f]+) ',line)
    if fp and len(r)==6 and r['enqueue_us']<=r['ready_us']<=r['start_us']<=r['done_us']:
        r['fingerprint']=fp[1]; frames.append(r)
frames.sort(key=lambda f:f['swap'])
out=[]
for nav in navigation['navigation']:
    if nav['op']!='push':continue
    a=nav['start_us'];b=nav['transition_end_us']
    before=[f for f in frames if f['done_us']<=a]
    inside=[f for f in frames if a<=f['done_us']<=b]
    prev,first=(before[-1] if before else None),(inside[0] if inside else None)
    # A sampled visible change needs a pair. Mark any gap in exchange IDs explicitly.
    row=dict(id=nav['id'],start=a,end=b,delivery_to_push_us=nav.get('receive_to_push_us'),logged_frames=len(inside))
    if prev:row['previous']={k:prev[k] for k in ('swap','done_us','fingerprint')}
    if first:
        row.update(first_observed=first,post_push_us=first['done_us']-a,consecutive=prev is not None and first['swap']==prev['swap']+1,changed=prev is not None and prev['fingerprint']!=first['fingerprint'])
    out.append(row)
print(json.dumps(out,indent=2))
