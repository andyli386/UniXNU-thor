from pathlib import Path
import re,sys,json,statistics
p=Path(sys.argv[1])
known=json.loads((p/'return-windows.json').read_text())['windows']
scans=[];touches=[]
for row in (p/'console.tsv').read_text().splitlines():
 t,l=row.split('\t',1);f=dict(re.findall(r'([a-z_]+)=([^\s]+)',l))
 if l.startswith('THOR SCANOUT V187:'):
  scans.append((int(f['at_us']),int(f['written']),int(f['frame']),f['state']))
 if 'Pong Touch: edge' in l and f.get('sent')=='1':touches.append(int(f['event_us']))
epochs=[]
for a,b in zip(scans,scans[1:]):
 dt=(b[0]-a[0])/1e6
 if not 0.4<=dt<=0.61:continue
 active=any(a[0]-100000<=t<=b[0] for t in touches)
 if not active:continue
 writes=b[1]-a[1]
 if not 0<=writes<=90:continue
 epochs.append((dt,writes, a[3],b[3],a,b))
print('all edge-adjacent windows including stagnant display',len(epochs),'writes',sum(i[1] for i in epochs),'time',sum(i[0] for i in epochs),'per_sec',sum(i[1] for i in epochs)/sum(i[0] for i in epochs))
for ident,(app,down,g,up,h,_) in known.items():
 rows=[s for s in scans if g<=s[0]<=h]
 if not rows: continue
 a,b=rows[0],rows[-1];dur=(b[0]-a[0])/1e6
 print(app,ident,'gesture_home', g,h, 'up_home_ms',round((h-up)/1000,2),'sample',a,b,'writes_per_s',round((b[1]-a[1])/dur,1) if dur else None)
