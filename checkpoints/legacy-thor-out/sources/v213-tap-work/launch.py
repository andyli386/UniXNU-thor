from pathlib import Path
from collections import defaultdict
from statistics import median
import re,csv
p=Path(__file__).resolve().parent
events=defaultdict(list)
for l in (p/'sb.tsv').read_text().splitlines():
 t,pid,_,tid,fmt,msg=l.split('\t',5)
 if pid=='5':events[fmt].append((float(t),msg))
for a in events.values():a.sort()
def hit(fmt,test,lo,hi):
 return next(((t,s) for t,s in events[fmt] if lo<=t<=hi and test(s)),(None,''))
def ms(a,b):
 if a is not None and b is not None:return round((a-b)*1000,3)
def opt(x):return float(x) if x else None
out=[]
for r in csv.DictReader((p/'align.csv').open()):
 b=r['bundle'];d=float(r['t']);u=d+float(r['dwell'])/1000
 if float(r['move'])>=2000:continue
 trans,description=hit('52e6d549',lambda s:'eventLabel: SBUIApplicationIconLaunchEventLabel' in s and ('sceneID:'+b+'-default') in s,u,u+.85)
 ptr=re.search(r'SBMainWorkspaceTransitionRequest: ([\w]+);',description)
 if not ptr:continue
 req,_=hit('52e6d57f',lambda s:ptr[1] in s and 'SBUIApplicationIconLaunchEventLabel' in s,u,trans)
 anim,_=hit('210dd0b',lambda s:s=='HomeToApp-Animating',trans,trans+.85)
 home,_=hit('52e702fb',lambda s:b+' | SBIconLocationRoot' in s,u,trans)
 out.append(dict(t=d,bundle=b,down_sb=opt(r['down_sb']),dwell=opt(r['dwell']),up_icon=ms(home,u),up_launch=ms(req,u),up_transaction=ms(trans,u),launch_transaction=ms(trans,req),transaction_animate=ms(anim,trans),launch_animate=ms(anim,req),up_animate=ms(anim,u),down_animate=ms(anim,d),up_write=opt(r['up_write'])))
with (p/'launch.csv').open('w') as f:
 w=csv.DictWriter(f,out[0].keys());w.writeheader();w.writerows(out)
print('ms: N min median p95(nearest rank) max')
import math
for k in list(out[0])[2:]:
 a=sorted(x[k] for x in out if x[k] is not None)
 print(k,len(a),*[round(v,2) for v in (min(a),median(a),a[math.ceil(.95*len(a))-1],max(a))] if a else [])
