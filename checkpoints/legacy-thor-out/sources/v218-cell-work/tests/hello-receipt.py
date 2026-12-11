"""Check the two directions of GLINK DONE independently on one Thor QRTR HELLO."""
from pathlib import Path
import json
import re
import runpy
import sys

test_root=Path(__file__).resolve().parent
legacy=runpy.run_path(str(test_root/'qrtr-receipt.py'))
analyze,trace,version,reject=(legacy[x] for x in ('analyze','trace','version','reject'))
mac='THOR IPCRTR V218: '
header='THOR QRTR V218: '
route='THOR QRTR V217: type=2 src_node=0 src_port=4294967294 dst_node=4294967295 service=0 instance=0 node=0 port=0'
tx='op=tx cmd=9 cid=1 value=0 chunk=52 left=0'
read='op=rx cmd={cmd} cid=2 value=0 chunk=0 left=0'

def fixture(send=True,done=6,credit=True):
    rows=[]
    outbound=complete=0
    for _,line in trace(parts=(52,)):
        if 'op=tx cmd=3 ' in line and send:
            # Last legacy event was our RX_DONE to acknowledge the modem's incoming HELLO.
            base=dict(re.findall(r'(tx_head|rx_tail)=([0-9]+)',rows[-1]))
            outbound=int(base['tx_head'])+72
            rpos=int(base['rx_tail'])
            rows.append(mac+f'frame={len(rows)+1} {tx} tx_head={outbound} rx_tail={rpos}')
            if done:
                complete=done
                rows.append(mac+f'frame={len(rows)+1} '+read.format(cmd=done)+f' tx_head={outbound} rx_tail={rpos+8}')
        if outbound:
            line=re.sub(r'(tx_head|tx_tail)=([0-9]+)',lambda m:m[1]+'='+str(int(m[2])+72),line)
        if complete:
            line=re.sub(r'(rx_tail|rx_head)=([0-9]+)',lambda m:m[1]+'='+str(int(m[2])+8),line)
        if 'frame=' in line:
            line=re.sub(r'frame=[0-9]+',f'frame={len(rows)+1}',line)
        if 'final=' in line:
            rows+=[route, header+f'local=1 credit_frame={5 if credit else 0} credit_id=0 credit_size={1024 if credit else 0} tx_end={outbound} done={complete}']
        rows.append(line)
    return list(enumerate(rows,3))

def edit(rows,selector,field,old,new):
    out=[];changed=0
    for at,line in rows:
        if selector in line:
            pattern=r'(?<!\S)'+field+'='+str(old)+r'(?!\S)'
            line,n=re.subn(pattern,field+'='+str(new),line)
            changed+=n
        out.append((at,line))
    assert changed==1,(selector,field,old,new)
    return out

def without(rows,mark):
    out=[x for x in rows if mark not in x[1]]
    assert len(out)==len(rows)-1,mark
    return out

for send,done,credit,status in [(True,6,True,'peer-completed'),(True,14,True,'peer-completed'),
                                 (True,0,True,'sent-unconfirmed'),(False,0,True,'not-sent'),
                                 (False,0,False,'not-sent')]:
    rows=fixture(send,done,credit)
    out=analyze(rows,version)
    assert out['clean_close'] and out['hello_reply']['status']==status and out['qrtr_services']=='unobserved'
    assert out['hello_reply']['peer_rx_done']==bool(done) and out['hello_reply']['packet_sent']==bool(send)
    assert out['sim_and_registration']=='untested'
    assert 'hello_reply' not in analyze(rows[:-1],version)

rows=fixture()
assert analyze(edit(rows,'THOR QRTR V217','dst_node',4294967295,1),version)['hello_reply']['peer_rx_done']
for selector,field,old,new in [
 (mac+'frame=11','cid',1,2),(mac+'frame=11','value',0,1),(mac+'frame=11','chunk',52,48),
 (mac+'frame=11','left',0,4),(mac+'frame=11','tx_head',144,136),
 (mac+'frame=12','cid',2,1),(mac+'frame=12','value',0,9),(mac+'frame=12','cmd',6,7),
 (mac+'frame=12','chunk',0,52),(mac+'frame=12','left',0,8),(mac+'frame=12','rx_tail',608,600),
 ('THOR QRTR V217','src_node',0,1),('THOR QRTR V217','src_node',0,4294967295),
 ('THOR QRTR V217','dst_node',4294967295,5),('THOR QRTR V217','src_port',4294967294,65535),
 ('THOR QRTR V216','port',4294967294,65535),
 (header,'local',1,2),(header,'credit_frame',5,0),(header,'credit_frame',5,6),
 (header,'credit_size',1024,51),(header,'credit_id',0,1),(header,'tx_end',144,72),
 (header,'done',6,14)]:
    reject(edit(rows,selector,field,old,new))
for mark in [route,header,mac+'frame=11',mac+'frame=12','op=tx cmd=6 ']:
    reject(without(rows,mark))
def swapped(a,b):
    out=rows.copy();out[a],out[b]=out[b],out[a];return out
reject(swapped(9,10));reject(swapped(10,11));reject(swapped(-2,-3))
reject(rows[:-1]+rows[-2:])
assert 'hello_reply' not in analyze(trace(),version)

if len(sys.argv)>1:
    cap=Path(sys.argv[1])
    boot=json.loads((cap/'manifest.json').read_text())['volumes']['Data']['app_diagnostics_darwin_boot']
    new=runpy.run_path(str(test_root.parent/'verify-channel-receipt.py'))['verify']
    old=runpy.run_path(str(test_root.parent.parent/'v217-unified/verify-channel-receipt.py'))['verify']
    original=old(cap,boot)
    actual=new(cap,boot)
    assert json.dumps(actual,indent=2)==json.dumps(original,indent=2) and actual['clean_close']
    assert actual['route']['type']==2 and 'hello_reply' not in actual
    print('PASS byte-for-byte v217 hardware receipt replay',boot)
print('PASS bounded AP HELLO, advertised peer credit, separate local/remote DONE, both remote ACK opcodes, late/missing/forged evidence and no QRTR service claim')
