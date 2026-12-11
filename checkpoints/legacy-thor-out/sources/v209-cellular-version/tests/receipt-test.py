import runpy
from pathlib import Path
v=runpy.run_path(str(Path(__file__).resolve().parents[1]/'verify-receipt.py'))
def fixture(frames,result='agreed',**overrides):
    tx=rx=offers=ack=match=ver=feat=0;ls=[]
    for i,(op,cmd,f) in enumerate(frames,1):
        if op=='tx':tx+=8;offers+=not cmd;ack+=cmd
        else:
            rx+=8
            if cmd==0:ver,feat=1,f
            elif f==0:match=1
        ls.append((i,v['prefix']+f'frame={i} op={op} cmd={cmd} version=1 features={f:#x} tx_head={tx} rx_tail={rx}'))
    d=dict(final=result,offer=offers,peer_version=ver,peer_features=feat,sent_ack=ack,matching_ack=match,frames=len(ls),
           managed=int(bool(ls)),tx_head=tx,rx_tail=rx,blocked_cmd=65535,tx_tail=tx,rx_head=rx)
    d.update(overrides);ls.append((len(ls)+1,v['prefix']+' '.join(f'{k}={d[k]}' for k in v['fields_end'])))
    return ls
std=[('tx',0,0),('rx',0,7),('tx',1,0),('rx',1,0)]
d=v['decode']
assert d(fixture(std))['version_agreed']
assert d(fixture(std[:-1]+[('rx',1,7),('tx',0,0),('rx',1,0)]))['version_agreed']
assert d([])['status']=='not-observed'
assert d(fixture([],'no-cold'))['status']=='observed'
assert d(fixture(std,'timeout',tx_tail=8))['status']=='observed'
assert d(fixture(std[:-1],'blocked',blocked_cmd=2,rx_head=24))['status']=='observed'
assert d(fixture(std)[1:])['status']=='incomplete'
assert d(fixture(std)[:-1])['status']=='incomplete'
def bad(ls):
 try:d(ls)
 except ValueError:return
 raise AssertionError(ls)
for x in (fixture(std,tx_tail=8),fixture(std,rx_head=8),fixture(std,managed=0),fixture(std,peer_features=0),fixture(std,tx_tail=17),
          fixture(std[:-1]),fixture(std,'blocked'),fixture(std,'blocked',blocked_cmd=0),fixture(std,tx_head=24),fixture(std+std),
          fixture([('rx',1,0)]),fixture([('tx',0,7)]+std[1:]),fixture([('tx',0,0),('rx',1,0)])):bad(x)
for outcome in ('no-cold','evidence-missing'):bad(fixture(std,outcome))
for outcome in ('unsupported','budget'):bad(fixture([],outcome))
invalid=v['report_lines'](fixture(std,tx_tail=8),'test-session')
assert invalid['status']=='invalid' and not invalid['version_agreed'] and not invalid['pas4']['ready_observed']
p=fixture(std);bad([p[0],p[1],(3,p[2][1].replace('tx_head=16','tx_head=8')),*p[3:]])
bad(fixture(std)+[fixture(std)[-1]])
print('PASS bounded transcript, bilateral v1/zero optional features, malformed/order/gaps, remote drain separate from PAS state')
