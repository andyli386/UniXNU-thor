from pathlib import Path
import sys,runpy,json,re,collections
root=Path(sys.argv[1]); uid=json.loads((root/'manifest.json').read_text())['volumes']['Data']['app_diagnostics_darwin_boot']
clock=runpy.run_path('v206-cadence/console-clock.py'); common=clock['common']
lines,boots,later=clock['console'](root,common['records_for'](root),uid)
assert len(boots)==2 and set(boots.values())=={uid} and not later
roles=[];frames={}; edges=collections.defaultdict(dict);gaps=[];cues=[]
for t,l in lines:
 f=common['fields'](l)
 if l.startswith('THOR APP ROLE V205:'):roles.append((int(f['at_us']),int(f['foreground']),f['name']))
 if 'Pong Touch: edge' in l and f.get('sent')=='1':edges[int(f['contact'])][int(f['type'])]=(int(f['event_us']),int(f['x']),int(f['y']),int(f['max_dx']),int(f['max_dy']))
 if l.startswith('PONG TOUCH FRAME:'):frames[int(f['swap'])]=(int(f['done_us']),int(f['enqueue_us']),int(f['ready_us']),int(f['start_us']),f['fp'])
 if l.startswith('PONG TOUCH FRAME GAP:'):gaps.append((int(f['previous_us']),int(f['done_us']),int(f['enqueue_us']),int(f['ready_us']),int(f['touch_us']),int(f['swap'])))
 if l.startswith('PONG SWITCHER V'):cues.append((t,l))
print('UUID',uid,'roles',len(roles),'receipts',len(frames),'contacts',len(edges),'gaps',len(gaps),'switcher',len(cues),'cue states',collections.Counter(common['fields'](l).get('state') for _,l in cues))
print('sample switcher',cues[:2]);print('continuous return candidate after upward bottom-edge input; actual home visibility requires SpringBoard window events')
events=[]
for contact,e in edges.items():
 if 1 not in e or 3 not in e:continue
 down,x0,y0,_,_=e[1];up,x1,y1,dx,dy=e[3]
 if y0<60000 or y0-y1<4200 or y0-y1<abs(x1-x0):continue
 matches=[(t,n) for t,fg,n in roles if not fg and down-50000<t<up+1700000]
 if not matches:continue
 t,name=min(matches,key=lambda a:abs(a[0]-up))
 window=(down-30000,min(t+400000,up+1800000))
 selected=sorted([(d,s,en,rd,start,fp) for s,(d,en,rd,start,fp) in frames.items() if window[0]<=d<=window[1]])
 near=[(s2,round((d2-d1)/1000,2),round((en2-d1)/1000,2),round((rd2-en2)/1000,2),round((d2-rd2)/1000,2),fp1!=fp2,round((d2-up)/1000)) for (d1,s1,en1,rd1,start1,fp1),(d2,s2,en2,rd2,start2,fp2) in zip(selected,selected[1:]) if s2==s1+1 and d2-d1>=25000]
 gl=[(s,round((d-prev)/1000,2),round((en-prev)/1000,2),round((rd-en)/1000,2),round((d-rd)/1000,2),round((d-up)/1000)) for prev,d,en,rd,tc,s in gaps if down<=prev and d<=window[1]]
 print('contact',contact,down,up,'role',name,t,'offset',t-up,'receipts',len(selected),'consecutive',sum(b[1]==a[1]+1 for a,b in zip(selected,selected[1:])),'changing',sum(a[5]!=b[5] for a,b in zip(selected,selected[1:])),'pairs',near,'explicit',gl)
 events.append((contact,down,up,name,t))
print('matched roles',len(events),'total unique backgrounds',sum(not y for _,y,n in roles))
print('sub100 adjacent across full boot, changed:',[(s,round((f[0]-frames[s-1][0])/1000,1),round((f[1]-frames[s-1][0])/1000,1),round((f[2]-f[1])/1000,1),round((f[0]-f[2])/1000,1)) for s,f in frames.items() if s-1 in frames and f[4]!=frames[s-1][4] and 40000<=f[0]-frames[s-1][0]<100000][-40:])
