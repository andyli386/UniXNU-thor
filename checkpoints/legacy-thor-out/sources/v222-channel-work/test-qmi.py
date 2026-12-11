"""Check the SSCTL read-only service query and retain older wire receipts verbatim."""
from pathlib import Path
import re
import runpy
root=Path(__file__).resolve().parent
old=runpy.run_path(str(root/'test-extended.py'))
analyze=old['analyze']
version=old['version']
def fixture(body=20,done=14,done_late=False,result=0,send=True,respond=True):
    base=old['fixture']([(43,(52,))])
    previous=old['base']
    lines=[]
    summaries=[]
    num=dx=dy=sent=tail=0
    for _,line in base:
        if line.startswith('THOR QRTR V221: '):
            line=line.replace('instance=1 ','instance=2 ')
        if 'op=tx cmd=3 ' in line and send:
            tx,rx=map(int,re.search(r'tx_head=(\d+) rx_tail=(\d+)',lines[-1]).groups())
            start_tx,start_rx=tx,rx
            def add(tag,op,cmd,val,ch,left,txlen,rxlen,req_tail=0):
                nonlocal tx,rx,num
                tx+=txlen;rx+=rxlen;num+=1
                x=f'THOR IPCRTR V{tag}: frame={num} op={op} cmd={cmd} cid={1 if op=="tx" else 2} value={val} chunk={ch} left={left} tx_head={tx} rx_tail={rx}'
                if tag==221:x+=f' intent=4 grant_tail={req_tail}'
                lines.append(x)
            # Base synthetic HELLO fixture's peer intent is stored in its V218 receipt.
            hello=next(s for _,s in base if s.startswith('THOR QRTR V218: '))
            peer_id=int(re.search(r'credit_id=(\d+)',hello)[1])
            tail=tx
            add(222,'tx',9,peer_id,44,0,64,0);sent=tx
            if done and not done_late:add(222,'rx',done,peer_id,0,0,0,8)
            if respond:
                size=32+((body+3)//4)*4
                add(221,'rx',7,size,0,0,0,8,tx)
                add(221,'tx',5,size,0,0,16,0)
                add(221,'tx',8,1,0,0,8,0);grant=tx
                chunks=[size] if size<=64 else [64,size-64]
                left=size
                for j,chunk in enumerate(chunks):
                    left-=chunk
                    add(221,'rx',12 if j else 9,4,chunk,left,0,16+((chunk+7)//8)*8)
                add(221,'tx',6,4,0,0,8,0)
                fields=dict.fromkeys(previous['fields'],0)
                fields.update(credit=size,grant_end=grant,fragments=len(chunks),bytes=size,complete=1,version=1,type=1,length=body,src_node=0,src_port=7,dst_node=1,dst_port=16384,command=0x1f000102)
                summaries.append('THOR QRTR V221: intent=4 '+' '.join(f'{k}={v}' for k,v in fields.items()))
            if done and done_late:add(222,'rx',done,peer_id,0,0,0,8)
            dx,dy=tx-start_tx,rx-start_rx
        if ': frame=' in line:
            num+=1
            line=re.sub(r': frame=\d+',f': frame={num}',line)
        if ': frame=' in line or ': final=' in line:
            line=re.sub(r'(tx_head|tx_tail|rx_tail|rx_head)=(\d+)',lambda m:m[1]+'='+str(int(m[2])+(dx if m[1].startswith('tx') else dy)),line)
        if ': final=' in line:
            lines.extend(summaries)
            ok=send and respond
            vals=dict(selected=1,source_intent=3 if send else 0,peer_node=0,peer_port=7 if send else 0,local_port=16384,txn=1,msg=31,queried=34,tx_end=sent,send_tail=tail,done=done if send else 0,response_intent=4 if ok else 0,body=body if ok else 0,tlvs=(1 if body==14 else 2) if ok else 0,result=result if ok else 0,error=5 if ok and result else 0)
            lines.append('THOR QMI V222: '+' '.join(f'{k}={v}' for k,v in vals.items()))
        lines.append(line)
    return list(enumerate(lines,3))
def reject(rows):
    try:r=analyze(rows,version)
    except ValueError:return
    assert not r.get('established') and 'qmi' not in r
def edit(rows,marker,key,value,occurrence=0):
    ix=[i for i,(_,s) in enumerate(rows) if marker in s][occurrence]
    t,s=rows[ix];s,n=re.subn(r'(?<= )'+key+r'=\d+',key+'='+str(value),s)
    assert n==1
    return rows[:ix]+[(t,s)]+rows[ix+1:]
for result in [0,1]:
 for length in [14,20,58,128]:
  for done in [0,6,14]:
   for late in [False,True]:
    r=analyze(fixture(length,done,late,result),version)
    assert r['qmi']['status']==('service-replied' if result==0 else 'service-returned-error')
    assert r['sim_and_registration']=='untested'
for done in (0,6,14):
 assert analyze(fixture(done=done,respond=False),version)['qmi']['status']==('peer-completed' if done else 'sent-unconfirmed')
assert analyze(fixture(send=False,respond=False),version)['qmi']['status']=='not-sent'
rows=fixture()
for key,value in dict(source_intent=2,peer_node=1,peer_port=88,txn=2,msg=32,queried=33,send_tail=0,tx_end=8,done=0,response_intent=3,body=12,tlvs=0,result=9,error=9).items():
 reject(edit(rows,'THOR QMI V222:',key,value))
for key,value in dict(value=0xffffffff,cid=99,chunk=52,left=1,tx_head=0,rx_tail=0).items():
 reject(edit(rows,'THOR IPCRTR V222:',key,value))
for key,value in dict(src_port=9,dst_node=0,dst_port=1,length=18,command=0,confirm=1,type=5).items():
 reject(edit(rows,'THOR QRTR V221: intent=4',key,value))
reject(edit(rows,'THOR QRTR V221: intent=3','service',44))
reject(edit(rows,'THOR QRTR V221: intent=3','instance',3))
reject(edit(rows,'THOR IPCRTR V218:', 'cmd',6,1))
reject(edit(rows,'THOR QRTR V218:','done',6))
reject(edit(fixture(respond=False),'THOR QMI V222:','tlvs',1))
assert 'qmi' not in analyze(rows[:-1],version)
print('PASS SSCTL valid reply/error, one-shot and unsent, late DONE, 160-byte credit ceiling, clock/route/credit/endpoint/transaction/length/TLV rejection and original V221 real receipt')
