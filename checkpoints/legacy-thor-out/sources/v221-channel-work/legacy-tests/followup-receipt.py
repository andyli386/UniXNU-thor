from pathlib import Path
import hashlib
import json
import re
import runpy
import sys

base=Path(__file__).resolve().parent
capture=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None
sys.argv=sys.argv[:1]
first=runpy.run_path(str(base/'hello-receipt.py'))
analyze=first['analyze']
version=first['version']

header='THOR QRTR V219: '
event='THOR IPCRTR V219: '
fields='credit grant_end fragments bytes complete version type length src_node src_port dst_node dst_port confirm command control service instance node port valid_server'.split()

def sample(parts=(20,32),kind=4,with_request=True,acked=True, summary_changes=None):
    rows=first['fixture'](True,14 if acked else 0,True)
    out=[]; frameno=0; dtx=drx=0; grant=used=0; inserted=False
    def add(op,cmd,cid,value,count,left,txlen,rxlen):
        nonlocal dtx,drx,frameno
        tx,rx=map(int,re.search(r'tx_head=(\d+) rx_tail=(\d+)',out[-1]).groups())
        dtx+=txlen;drx+=rxlen;frameno+=1
        out.append(event+f'frame={frameno} op={op} cmd={cmd} cid={cid} value={value} chunk={count} left={left} tx_head={tx+txlen} rx_tail={rx+rxlen}')
        return tx+txlen
    for _,line in rows:
        if 'op=tx cmd=3 ' in line and not inserted:
            if with_request:
                add('rx',7,2,52,0,0,0,8)
                add('tx',5,1,52,0,0,16,0)
                grant=add('tx',8,1,1,0,0,8,0)
                for i,n in enumerate(parts):
                    used+=n
                    add('rx',12 if i else 9,2,2,n,52-used,0,16+((n+7)//8*8))
                if used==52:add('tx',6,1,2,0,0,8,0)
            inserted=True
        if 'frame=' in line and ': frame=' in line:
            frameno+=1
            line=re.sub(r': frame=\d+',f': frame={frameno}',line)
        if ': frame=' in line or 'final=' in line:
            line=re.sub(r'(tx_head|tx_tail|rx_tail|rx_head)=(\d+)',lambda m:m[1]+'='+str(int(m[2])+(dtx if m[1].startswith('tx') else drx)),line)
        if 'final=' in line:
            vals=dict.fromkeys(fields,0)
            vals.update(credit=52 if with_request else 0,grant_end=grant,fragments=len(parts) if with_request else 0,bytes=used,complete=int(used==52))
            if used>=32: vals.update(version=1,type=kind,length=20,src_node=0,src_port=0xfffffffe,dst_node=1,dst_port=0xfffffffe)
            if used>=36: vals.update(command=kind)
            if used==52 and 2<=kind<=11: vals.update(control=kind)
            if used==52 and kind==4: vals.update(service=3,instance=1,node=0,port=7,valid_server=1)
            vals.update(summary_changes or {})
            out.append(header+' '.join(f'{k}={vals[k]}' for k in fields))
        out.append(line)
    return list(enumerate(out,3))
def reject(rows):
    try: out=analyze(rows,version)
    except ValueError:return
    assert not out.get('established') and not out.get('clean_close'),out
def mutate(rows,i,key,value):
    rows=rows.copy()
    at,line=rows[i];line,n=re.subn(r'(?<= )'+key+r'=\d+',key+'='+str(value),line)
    assert n==1,(i,key,rows[i])
    rows[i]=at,line
    return rows

for parts in [(),(12,),(32,),(36,),(52,),(20,32),(12,12,12,16)]:
    for kind in [1,2,4,5]:
        result=analyze(sample(parts,kind),version)
        assert result['clean_close'] and result['hello_reply']['peer_rx_done']
        assert result['followup_rx']['complete']==int(sum(parts)==52)
        assert result['qrtr_services']==('one-peer-announcement' if kind==4 and sum(parts)==52 else 'unobserved')
        assert result['sim_and_registration']=='untested'
assert analyze(sample(with_request=False,acked=False),version)['clean_close']
assert not analyze(sample(with_request=False),version)['followup_rx']['credit']
rows=sample()
for i,(at,row) in enumerate(rows):
    if row.startswith(event):
        for k,v in [('frame',0),('cid',65535),('value',0xffffffff),('chunk',200),('left',200),('tx_head',0),('rx_tail',0)]:
            reject(mutate(rows,i,k,v))
        reject(rows[:i]+rows[i+1:])
    if row.startswith(header):
        for k,v in [('credit',50),('grant_end',0),('fragments',0),('bytes',1),('complete',0),('version',2),
                    ('type',2),('length',4),('src_node',1),('src_port',0xffff),('dst_node',3),('dst_port',1),
                    ('confirm',1),('command',1),('control',0),('service',0),('node',1),('port',0),('port',0xfffffffe),('valid_server',0)]:
            reject(mutate(rows,i,k,v))
        reject(rows[:i]+rows[i+1:])
        reject(rows[:i+1]+rows[i:])
for changes in [{'src_node':2,'node':2}, {'src_port':0xffff},{'dst_node':2},{'confirm':1},{'service':0},{'port':0},{'port':0xfffffffe}]:
    rr=analyze(sample(summary_changes=dict(changes,valid_server=0)),version)
    assert rr['clean_close'] and rr['qrtr_services']=='unobserved'
for destination in [1,0xffffffff]:
    assert analyze(sample(summary_changes={'dst_node':destination}),version)['qrtr_services']=='one-peer-announcement'
def close_before(rows, before_index):
    # Move local CLOSE earlier and recompute both real FIFO positions.
    frames=[]
    summaries=[]
    tx=rx=16
    for _,row in rows:
        if ': frame=' in row:
            a,b=map(int,re.search(r'tx_head=(\d+) rx_tail=(\d+)',row).groups())
            frames.append((row,a-tx,b-rx))
            tx,rx=a,b
        else:summaries.append(row)
    closing=next(i for i,(row,*_) in enumerate(frames) if 'op=tx cmd=3 ' in row)
    frames.insert(before_index,frames.pop(closing))
    tx=rx=16
    out=[]
    for n,(row,dt,dr) in enumerate(frames,1):
        tx+=dt;rx+=dr
        row=re.sub(r'frame=\d+',f'frame={n}',row)
        row=re.sub(r'tx_head=\d+',f'tx_head={tx}',row)
        row=re.sub(r'rx_tail=\d+',f'rx_tail={rx}',row)
        out.append(row)
    return list(enumerate(out+summaries,3))
ix=next(i for i,(_,line) in enumerate(rows) if line.startswith(event) and 'op=rx cmd=9 ' in line)
for i in (ix,ix+1):
    late=analyze(close_before(rows,i),version)
    assert late['clean_close'] and late['qrtr_services']=='one-peer-announcement'
ix=next(i for i,(_,line) in enumerate(rows) if line.startswith(event) and 'op=rx cmd=7 ' in line)
reject(close_before(rows,ix))
reject(sample(acked=False))
assert not analyze(rows[:-1],version).get('followup_rx')
assert analyze(rows,dict(version,version_agreed=False))['status']=='missing-version-or-pas-evidence'
assert 'followup_rx' not in analyze(first['fixture'](),version)
if capture:
    repo=capture.parent
    old=runpy.run_path(str(repo/'v218-unified/verify-channel-receipt.py'))['verify']
    new=runpy.run_path(str(base.parent/'verify-channel-receipt.py'))['verify']
    boot=json.loads((capture/'manifest.json').read_bytes())['volumes']['Data']['app_diagnostics_darwin_boot']
    org=old(capture,boot);current=new(capture,boot)
    assert org==current and org['hello_reply']['status']=='peer-completed' and org['qrtr_services']=='unobserved'
    print('PASS exact v218 hardware receipt replay',boot)
print('PASS fresh post-HELLO credit, fragments/complete, local/peer cursors, header/route/source/endpoint, fail-closed edits, no registration inference')
