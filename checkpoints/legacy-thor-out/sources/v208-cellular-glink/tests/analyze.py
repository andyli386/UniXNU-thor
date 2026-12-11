import runpy
from pathlib import Path
r=Path(__file__).resolve().parents[1]
decode=runpy.run_path(str(r/'analyze-snapshot.py'))['decode']
yes=dict(auth_confirmed=True,ready_observed=True)
key='THOR MSS GLINK OBS: '
def row(phase,tick,head,offset=0x234):
    return (tick,key+f'phase={phase} ticks={tick} rc=0 present=7 sizes=32/16384/16384 part_off=0x4000 part_size=65536 desc_off=0x174 rx_off={offset} tx_tail=0 tx_head=0 rx_tail=0 rx_head={head} version_seen=1 version=1 features=0x1 ipcrtr_open_request=1 remote_cid=11')
def end(n,worker=1):return (10000,key+f'worker={worker} live_samples={n}')
cold=row('pre-auth',10,0);a=row('ready',20,8);b=row('stop-path',30,24)
old=decode([],yes);assert old=={'capture':'no-observer-markers'}
missing=decode([cold,end(0,0)],yes);assert missing['live_samples']==0 and not missing['inbound_ipcrtr_open_requests']
seen=decode([cold,a,b,end(2)],yes)
assert len(seen['remote_head_changes'])==2 and seen['inbound_ipcrtr_open_requests']==[20,30]
different=decode([cold,a,row('stop-path',30,24,0x558),end(2)],yes)
assert len(different['remote_head_changes'])==1
unstable=(20,key+'phase=stop-path ticks=20 rc=-11')
assert not decode([cold,unstable,b,end(2)],yes)['remote_head_changes']
for seq,verdict in (([cold,a,end(1)],{'ready_observed':False,'auth_confirmed':True}),([b,end(0)],yes),
                    ([cold,a,end(0)],yes),([cold,b,a,end(2)],yes),([cold,a],yes)):
    try:decode(seq,verdict);raise AssertionError('unexpected acceptance')
    except ValueError:pass
print('PASS scoped signed READY, worker missing, unstable reads, sample ordering and ring identity, old capture negative')
