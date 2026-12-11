from pathlib import Path
import re,bisect,json
p=Path(__file__).resolve().parent
console=(p.parent/'v219-rate-work/console.tsv').read_text().splitlines();alloc=[];touch=set();samples=[];gaps=[]
for line in console:
 a,line=line.split('\t',1);clock=int(a);fields={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)}
 if 'PONG GPU MEM: alloc backboardd' in line and fields.get('bytes')==64*1024*1024:alloc.append([clock-fields['elapsed_us'],clock,fields['prep_us']])
 if 'Pong Touch: edge' in line and fields.get('event_us'):touch.add(fields['event_us'])
 if line.startswith('THOR SCANOUT ') and 'touch_us' in fields:samples.append((fields['at_us'],fields['touch_us']))
 if fields.get('touch_us'):touch.add(fields['touch_us'])
 if 'PONG TOUCH FRAME GAP:' in line:gaps.append(fields)
touch=sorted(touch)
def truth(t):
 i=bisect.bisect_right(touch,t)
 # A subsequent absolute sample whose last touch is old enough certifies quiet time at t.
 after=next(((at,last) for at,last in samples if at>=t),None)
 if after and after[1]<=t-3000000:return 'confirmed quiet'
 if i and touch[i-1]>t-3000000:return 'active'
 return 'no recent retained input'
result=[]
for i,(begin,end,cost) in enumerate(alloc):
 trials=[]
 for n in (1,2,3):
  due=end+3000000*n;state=truth(due);trials.append((due,state))
  if state!='active':break
 following=next((g for g in gaps if g['previous_us']<=begin<=end<=g['enqueue_us']),None)
 result.append(dict(begin_us=begin,end_us=end,prep_us=cost,idle_trials=trials,same_unqueued_interval=following))
assert len(result)==5
(p/'replay.json').write_text(json.dumps(result,indent=2)+'\n')
for item in result:print(item['end_us'],item['prep_us'],item['idle_trials'],item['same_unqueued_interval'])
