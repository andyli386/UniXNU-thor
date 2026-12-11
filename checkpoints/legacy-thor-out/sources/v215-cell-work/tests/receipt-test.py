from pathlib import Path
import runpy
import copy
m=runpy.run_path(str(Path(__file__).resolve().parents[1]/'verify-channel-receipt.py'))
analyze=m['analyze']; prefix=m['prefix']
version={'version_agreed':True,'pas4':{'auth_confirmed':True,'ready_observed':True},
         'final':{'tx_head':16,'rx_tail':16,'tx_tail':16,'rx_head':16,'at_us':2}}
def transcript():
    tx=rx=16;rows=[]
    for n,(op,cmd,cid) in enumerate([('tx',2,1),('rx',2,12),('tx',4,12),('rx',4,1),('tx',3,1),('rx',3,12),('tx',11,12),('rx',11,1)],1):
        size=16 if cmd==2 else 8
        if op=='tx':tx+=size
        else:rx+=size
        rows.append((2+n,prefix+f'frame={n} op={op} cmd={cmd} cid={cid} tx_head={tx} rx_tail={rx}'))
    rows.append((11,prefix+f'final=closed established=1 rcid=12 local_ack=1 remote_close=1 close_ack=1 blocked_cmd=65535 tx_head={tx} tx_tail={tx} rx_tail={rx} rx_head={rx}'))
    return rows
def change(rows,n,a,b):
    c=rows.copy();t,s=c[n];assert a in s;c[n]=(t,s.replace(a,b));return c
def reject(rows):
    try:r=analyze(rows,version)
    except ValueError:return
    assert not r['established'] and not r['clean_close'],r
rows=transcript()
assert analyze(rows,version)['clean_close']
zero=[(t,s.replace('cid=12','cid=0')) for t,s in rows]
assert analyze(zero,version)['clean_close']
assert analyze(rows[:-1],version)['status']=='partial'
assert analyze([],version)['status']=='unobserved'
assert analyze(rows,dict(version,version_agreed=False))['status']=='missing-version-or-pas-evidence'
for i in range(8): reject(rows[:i]+rows[i+1:])
for i,a,b in [(1,'cid=12','cid=0'),(2,'cid=12','cid=13'),(3,'cid=1','cid=2'),(6,'cmd=11','cmd=4'),(7,'op=rx','op=tx'),(-1,'tx_tail=56','tx_tail=24'),(-1,'rx_head=56','rx_head=40'),(-1,'established=1','established=0')]:
    reject(change(rows,i,a,b))
reject(rows+rows[-1:])
raw=[(1,prefix+'final=version-unconfirmed established=0 rcid=0 local_ack=0 remote_close=0 close_ack=0 blocked_cmd=65535 tx_head=0 tx_tail=0 rx_tail=0 rx_head=0')]
assert analyze(raw,dict(version,version_agreed=False))['status']=='version-unconfirmed'
reject(raw)
old=Path(__file__).resolve().parents[1]/'build/receipt-previous.json'
import json
if old.exists() and old.stat().st_size:
    rec=json.loads(old.read_text());assert rec['status']=='unobserved' and not rec['established']
print('PASS synthetic complete and partial receipts, missing/reordered/wrong-CID/fabricated terminal; earlier boot cannot claim channel establishment')
# Hypothetical 16..64 backlog: validate an interleaved retained OPEN even
# when it has the same *local* CID as our OPEN (separate namespaces).
hprefix='THOR IPCRTR V213: '
with_held=[(3,hprefix+'frame=1 op=hold cmd=2 cid=1 len=16 priority=73 name=fixture-control tx_head=16 rx_tail=40')]
for t,r in rows:
    f,sep=r.split(': ',1)
    kv=dict(part.split('=',1) for part in sep.split())
    if 'frame' in kv: kv['frame']=str(int(kv['frame'])+1)
    for k in ('rx_tail','rx_head'):
        if k in kv: kv[k]=str(int(kv[k])+24)
    with_held.append((t+1,f+': '+' '.join(k+'='+v for k,v in kv.items())))
assert analyze(with_held,version)['clean_close']
for i,a,b in [(0,'len=16','len=15'),(0,'cid=1','cid=12'),(0,'name=fixture-control','name=IPCRTR'),
              (0,'priority=73','priority=65536'),(0,'rx_tail=40','rx_tail=32'),(0,'op=hold','op=tx')]:
    reject(change(with_held,i,a,b))
reject(with_held[1:])
blocked=[(3,hprefix+'held_head cid=0 len=65 priority=9 available=48'),
         (4,prefix+'final=blocked established=0 rcid=0 local_ack=0 remote_close=0 close_ack=0 blocked_cmd=2 tx_head=16 tx_tail=16 rx_tail=16 rx_head=64')]
assert analyze(blocked,version)['blocked_open']['len']==65
try: analyze(change(blocked,0,'available=48','available=40'),version)
except ValueError:pass
else:raise AssertionError('tampered head accepted')
assert analyze(blocked[:1],version)['status']=='partial'
print('PASS v213 boot-scoped retained OPEN names, IDs, priorities, exact RX cursors and blocked headers')
# Model one captured-size window with invented packets/counts, preserving
# both original CLOSE directions and the known close-handshake checks.
import re
pref='THOR IPCRTR V214: '
r=[]
for i,(t,line) in enumerate(rows):
    if i==5:
        r.append((t,pref+'frame=6 op=retire cmd=5 cid=12 packets=31 intents=32 tx_head=48 rx_tail=544'))
    if i>=5:
        line=re.sub(r'frame=(\d+)',lambda m:'frame='+str(1+int(m[1])),line)
        line=re.sub(r'(rx_tail|rx_head)=(\d+)',lambda m:m[1]+'='+str(504+int(m[2])),line)
        t+=1
    r.append((t,line))
assert analyze(r,version)['clean_close']
for args in [(5,'cid=12','cid=1'),(5,'packets=31','packets=0'),(5,'intents=32','intents=67'),
             (5,'packets=31','packets=33'),(5,'rx_tail=544','rx_tail=536'),(5,'op=retire','op=rx')]:
    reject(change(r,*args))
reject(r[:5]+r[6:])
b=[(3,pref+'intent_head cid=9 count=4294967295 available=24'),
   (4,prefix+'final=blocked established=0 rcid=0 local_ack=0 remote_close=0 close_ack=0 blocked_cmd=5 tx_head=16 tx_tail=16 rx_tail=16 rx_head=40')]
assert analyze(b,version)['blocked_intent']['cid']==9
try: analyze(change(b,0,'available=24','available=16'),version)
except ValueError:pass
else:raise AssertionError('malformed blocked INTENT accepted')
print('PASS boot-gated INTENT retire transcript, exact byte accounting, outstanding close and blocked headers')
# Two AP/modem namespaces, a zero grant, and an independently completed CLOSE.
req='THOR IPCRTR V215: '
q=[]
for i,(t,line) in enumerate(rows):
    if i==5:
        q.append((t,req+'frame=6 op=rx cmd=7 cid=12 value=2048 tx_head=48 rx_tail=48'))
        q.append((t+1,req+'frame=7 op=tx cmd=8 cid=1 value=0 tx_head=56 rx_tail=48'))
    if i>=5:
        line=re.sub(r'frame=(\d+)',lambda m:'frame='+str(2+int(m[1])),line)
        line=re.sub(r'(tx_head|tx_tail|rx_tail|rx_head)=(\d+)',lambda m:m[1]+'='+str(8+int(m[2])),line)
        t+=2
    q.append((t,line))
assert analyze(q,version)['clean_close']
for args in [(5,'cid=12','cid=1'),(5,'value=2048','value=0'),(6,'cid=1','cid=12'),
             (6,'value=0','value=1'),(6,'tx_head=56','tx_head=48')]:
    reject(change(q,*args))
reject(q[:6]+q[7:])
reject(q[:5]+q[6:])
b=[(3,req+'request_head cid=3 size=128 available=24'),
   (4,prefix+'final=blocked established=0 rcid=0 local_ack=0 remote_close=0 close_ack=0 blocked_cmd=7 tx_head=16 tx_tail=16 rx_tail=16 rx_head=40')]
assert analyze(b,version)['blocked_request']['size']==128
try: analyze(change(b,0,'available=24','available=16'),version)
except ValueError:pass
else:raise AssertionError('malformed blocked REQUEST accepted')
print('PASS v215 request and refusal transcript, CID/size/grant, both close controls and blocked head')
