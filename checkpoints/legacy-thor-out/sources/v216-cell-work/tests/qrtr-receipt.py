from pathlib import Path
import runpy
m=runpy.run_path(str(Path(__file__).with_name('receipt-test.py')))
version,analyze,reject=m['version'],m['analyze'],m['reject']
p='THOR IPCRTR V212: ';r='THOR IPCRTR V215: ';q='THOR IPCRTR V216: ';h='THOR QRTR V216: '
def trace(parts=(11,41),typ=2,valid=True):
 rows=[];tx=rx=16
 def add(pre,op,cmd,cid,n,other=''):
    nonlocal tx,rx
    if op=='tx':tx+=n
    else:rx+=n
    body=f'frame={len(rows)+1} op={op} cmd={cmd} cid={cid} tx_head={tx} rx_tail={rx}'
    rows.append((len(rows)+3,pre+body+other))
 add(p,'tx',2,1,16);add(p,'rx',2,2,16);add(p,'tx',4,2,8);add(p,'rx',4,1,8)
 add('THOR IPCRTR V214: ','retire',5,2,480,' packets=30 intents=30')
 add(r,'rx',7,2,8,' value=52')
 add(q,'tx',5,1,16,' value=52 chunk=0 left=0')
 add(r,'tx',8,1,8,' value=1')
 end=tx;used=0
 for i,n in enumerate(parts):
    used+=n;add(q,'rx',12 if i else 9,2,16+((n+7)//8)*8,f' value=1 chunk={n} left={52-used}')
 if used==52:add(q,'tx',6,1,8,' value=1 chunk=0 left=0')
 add(p,'tx',3,1,8);add(p,'rx',3,2,8);add(p,'tx',11,2,8);add(p,'rx',11,1,8)
 hdr=f'version=1 type={typ} length=20 port=4294967294' if used>=32 else 'version=0 type=0 length=0 port=0'
 cmd=(typ if valid else 1) if used>=36 else 0
 ctrl=typ if used==52 and valid and 2<=typ<=11 else 0
 rows.append((len(rows)+3,h+f'credit=52 grant_end={end} fragments={len(parts)} bytes={used} complete={int(used==52)} {hdr} command={cmd} control={ctrl}'))
 rows.append((len(rows)+3,p+f'final=closed established=1 rcid=2 local_ack=1 remote_close=1 close_ack=1 blocked_cmd=65535 tx_head={tx} tx_tail={tx} rx_tail={rx} rx_head={rx}'))
 return rows
for parts in [(),(11,),(52,),(11,41),(10,15,17,10)]:
 for typ,valid in [(2,True),(4,True),(1,True),(2,False)]:
    rep=analyze(trace(parts,typ,valid),version)
    assert rep['clean_close'] and rep['one_rx']['control']==(typ if sum(parts)==52 and valid and typ!=1 else 0)
rows=trace()
for i,(t,line) in enumerate(rows):
 if any(x in line for x in ['op=rx cmd=7','op=tx cmd=5','op=tx cmd=8','op=rx cmd=9','op=rx cmd=12','op=tx cmd=6','THOR QRTR']):
    reject(rows[:i]+rows[i+1:])
for i,a,b in [(6,'value=52','value=53'),(7,'value=1','value=0'),(8,'cid=2','cid=0'),(8,'left=41','left=40'),(9,'op=rx cmd=12','op=rx cmd=9'),(10,'value=1','value=17'),(-2,'control=2','control=4'),(-2,'grant_end=64','grant_end=56'),(-2,'complete=1','complete=0'),(-2,'port=4294967294','port=42')]:
 assert a in rows[i][1],rows[i]
 reject(m['change'](rows,i,a,b))
assert 'one_rx' not in analyze([rows[-2]],version)
print('PASS selected idle/partial/complete, control/data separation, truncated/reordered frames, wrong channel, fragment, grant, IDs, credit and transport/report crosscheck')
