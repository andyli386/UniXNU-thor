"""Replay public transport fields following a validated first server announcement."""
from pathlib import Path
import re
import runpy
work=Path(__file__).resolve().parent
base=runpy.run_path(str(work/'legacy-tests/followup-receipt.py'))
version,analyze=base['version'],base['analyze']

def fixture(servers):
    rows=base['sample'](parts=(52,))
    out=[]
    extra=[]
    number=delta_tx=delta_rx=0
    for _,line in rows:
        if 'op=tx cmd=3 ' in line:
            tx,rx=map(int,re.search(r'tx_head=(\d+) rx_tail=(\d+)',out[-1]).groups())
            orig_tx,orig_rx=tx,rx
            for intent,(service,parts) in enumerate(servers,3):
                def add(op,cmd,value,chunk,left,dt,dr):
                    nonlocal number,tx,rx
                    old_tail=tx if (op,cmd)==('rx',7) else 0
                    number+=1;tx+=dt;rx+=dr
                    out.append(f'THOR IPCRTR V221: frame={number} op={op} cmd={cmd} cid={1 if op=="tx" else 2} value={value} chunk={chunk} left={left} tx_head={tx} rx_tail={rx} intent={intent} grant_tail={old_tail}')
                add('rx',7,52,0,0,0,8)
                add('tx',5,52,0,0,16,0)
                add('tx',8,1,0,0,8,0)
                grant=tx
                used=0
                for j,n in enumerate(parts):
                    used+=n
                    add('rx',12 if j else 9,intent,n,52-used,0,16+((n+7)//8)*8)
                if used==52:add('tx',6,intent,0,0,8,0)
                fields=dict.fromkeys(base['fields'],0)
                fields.update(credit=52,grant_end=grant,fragments=len(parts),bytes=used,complete=int(used==52))
                if used>=32:fields.update(version=1,type=4 if service else 5,length=20,src_node=0,src_port=0xfffffffe,dst_node=1,dst_port=0xfffffffe)
                if used>=36:fields.update(command=4 if service else 5)
                if used==52:
                    fields.update(control=4 if service else 5)
                    if service:fields.update(service=service,instance=1,port=7,valid_server=1)
                extra.append('THOR QRTR V221: intent='+str(intent)+' '+' '.join(f'{k}={v}' for k,v in fields.items()))
            delta_tx,delta_rx=tx-orig_tx,rx-orig_rx
        if ': frame=' in line:
            number+=1
            line=re.sub(r': frame=\d+',f': frame={number}',line)
        if ': frame=' in line or ': final=' in line:
            line=re.sub(r'(tx_head|tx_tail|rx_tail|rx_head)=(\d+)',lambda m:m[1]+'='+str(int(m[2])+(delta_tx if m[1].startswith('tx') else delta_rx)),line)
        if ': final=' in line:out.extend(extra)
        out.append(line)
    return list(enumerate(out,3))
same=fixture([(3,(52,))]); result=analyze(same,version)
assert result['clean_close'] and result['distinct_servers']==1
for count in (1,2,3):
    rows=fixture([(10+k,(12,12,12,16)) for k in range(count)])
    res=analyze(rows,version)
    assert res['clean_close'] and res['distinct_servers']==count+1 and res['sim_and_registration']=='untested'
for parts in [(),(12,),(32,),(36,),(52,)]:
    r=analyze(fixture([(0,parts)]),version)
    assert r['clean_close'] and r['further_rx'][0]['valid_server']==0
def bad(rows):
    try:r=analyze(rows,version)
    except ValueError:return
    assert not r['clean_close'] and not r['established']
bad(fixture([(3,(52,))]*4));bad(fixture([(0,(52,)),(12,(52,))]));bad(fixture([(4,(12,)),(12,(52,))]))
rows=fixture([(10,(20,32)),(11,(52,)),(12,(52,))])
for i,(at,line) in enumerate(rows):
    if 'V221:' not in line:continue
    bad(rows[:i]+rows[i+1:])
    def change(key,new):
        line2,n=re.subn(r'(?<= )'+key+r'=\d+',key+'='+str(new),line)
        assert n==1
        return rows[:i]+[(at,line2)]+rows[i+1:]
    bad(change('intent',6))
    if ' IPCRTR ' in line:
        for k in ('frame','cid','tx_head','rx_tail'):
            bad(change(k,65535))
        if 'op=rx cmd=7' in line:
            bad(change('grant_tail',0));bad(change('grant_tail',65535))
        else:bad(change('grant_tail',8))
    else:
        for k,v in [('credit',51),('complete',0),('grant_end',0),('dst_node',99),('valid_server',0)]:
            bad(change(k,v))
assert 'further_rx' not in analyze(rows[:-1],version)
print('PASS extension 0-3 slots, distinct and duplicate announcements, fragmented/incomplete and non-service packets, prior RX_DONE cursor, forged fields, ordering and terminal close')
