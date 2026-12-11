from pathlib import Path
import re,json,collections,sys
p=Path(__file__).resolve().parent
c=[(int(x.split('\t',1)[0]),x.split('\t',1)[1]) for x in (p/'console.tsv').read_text().splitlines()]
def f(s):return dict(re.findall(r'\b([A-Za-z_0-9]+)=([^ ]+)',s))
def show(x):return f'{x[0]/1e6:10.6f} {x[1]}'
j=[(int(f(x).get('sample_us',f(x).get('event_us',0))),x) for x in (p/'journal.tsv').read_text().splitlines()]
types={'touch':r'Pong Touch: edge ','scanout':r'THOR SCANOUT','gpu':r'THOR GPU V183: owner=backboardd','display':r'PONG FB V181 WATCH','copy':r'PONG TOUCH FRAME:','writer':r'PONG FRAME READY','panel':r'THOR DISPLAY|DPU.*panel','fence':r'GPU WAIT V167|gpu slow','spare':r'PREWARM|DEMAND SPARE','gpu-activity':r'PONG GPU |\[gpu ','fault':r'panic\(cpu|watchdog timeout|GPU FAULT|SMMU FAULT|fatal error','last':r'.'}
for k,pat in types.items():
 a=[(t,s) for t,s in c if re.search(pat,s,re.I)]
 print(f'\n{k} count={len(a)}')
 for v in a[-(2 if k=='last' else 3):]:print(show(v))
print('\njournals')
for owner in sorted(set(f(s).get('role') for t,s in j)):
 a=[(t,s) for t,s in j if f(s).get('role')==owner]
 print(owner,len(a))
 for v in a[-4:]:print(show(v))
print('\nlatest userland trace')
a=[]
for l in (p/'v219/sb.tsv').read_text().splitlines():
 try:t,pid,kind,tid,fmt,msg=l.split('\t',5)
 except ValueError:continue
 a.append((int(float(t)*1e6),msg,int(pid),int(tid)))
a.sort()
for pid in [5,41]:
 x=[v for v in a if v[2]==pid]; print('pid',pid,'count',len(x))
 for v in x[-4:]:print(show(v[:2])[:500],v[3])
print('\nfinal sb drag')
for v in [v for v in a if re.search(r'Dragging|Decelerating|WillBeginDrag|DidEndDrag|SBIconScrollView|home screen scroll', v[1],re.I)][-10:]:
 print(show(v[:2])[:500],v[3])
