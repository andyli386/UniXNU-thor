from pathlib import Path
import runpy
import copy
m=runpy.run_path(str(Path(__file__).resolve().parents[1]/'verify-receipt.py'))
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
