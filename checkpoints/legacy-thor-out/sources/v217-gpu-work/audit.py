"""Report v216's graphics, request and physical-copy evidence from one confirmed boot."""
import collections,json,re,sys
from pathlib import Path
p=Path(__file__).resolve().parent
def fields(s):
 return dict(re.findall(r'(\w+)=([^ ]+)',s))
def value(s,k):
 v=fields(s).get(k,'0');return int(v.split('/')[0],0)
rows=[(int(t),s) for t,s in (l.split('\t',1) for l in (p/'console.tsv').read_text().splitlines())]
boot=(p/'boot.txt').read_text().strip()
release=json.loads((p.parent/'v216-unified/unified-verification.json').read_text())
journal=(p/'journal.tsv').read_text().splitlines()
matcher={'role':'THOR APP ROLE','exec':'THOR TARGET EXEC','edge':'Pong Touch: edge', 'scan':'THOR SCANOUT V187:','physical_copy':'PONG TOUCH FRAME:', 'gap':'PONG TOUCH FRAME GAP:', 'precopysample':'PONG GPU COLOR:', 'gpu_client':'THOR GPU V183: owner=backboardd', 'aggregates':'PONG FRAME READY:', 'slow_fence':'[gpu slow]', 'retire_details':'[gpu retire detail]', 'wait_detail':'PONG GPU WAIT V167:', 'bo_map':'PONG GPU MEM: map', 'map_phases':'map_phase_valid=', 'vm_phase':'[vm map]', 'fbwatch':'PONG FB V181 WATCH:', 'surface_failure':'PONG IOSURFACE: swap=', 'stall':'PONG GPU PRODUCER', 'fault':'gpu fault', 'cp_hang':'hang detect', 'fatal':'panic(cpu'}
d={k:[(t,s) for t,s in rows if v in s] for k,v in matcher.items()}
out={'boot':boot,'last_console':rows[-1],'events':dict((k,len(l)) for k,l in d.items()),'latest':dict((k,l[-5:]) for k,l in d.items() if l)}
out['renderer']={k:v['uuid'] for k,v in release['runtime'].items() if k in ('PongMetalBridge.dylib','libvulkan_freedreno.dylib')}
out['renderer_lines']=[s for s in journal if any(v in s for v in out['renderer'].values())][:6]
out['signaled_gpu_clients']=dict(collections.Counter((fields(s).get('owner','-'),fields(s).get('last_pid','-')) for _,s in rows if s.startswith('THOR GPU V183') and value(s,'last_fence')>0).most_common())
out['signaled_gpu_clients']={','.join(k):v for k,v in out['signaled_gpu_clients'].items()}
out['last_roles']=d['role'][-14:];out['frame_stats']=d['aggregates'][-6:]
out['large_maps']=[(t,s) for t,s in d['bo_map'] if value(s,'bytes')>=32*2**20]
seen={}
for _,s in d['retire_details']:
 if (cp:=value(s,'cp_end_us')) and (end:=value(s,'observed_us'))>=cp:seen[value(s,'fence')]=dict(cp_end=cp,first_irq=value(s,'first_irq_us'),observed=end,gap_us=end-cp)
for _,s in d['wait_detail']:
 f=value(s,'fence')
 if f in seen and value(s,'submit_us'):
  seen[f].update(first_poll_us=value(s,'first_poll_us'),gate_max_us=value(s,'gate_max_us'))
out['slow_samples']=seen
(p/'gpu-audit.json').write_text(json.dumps(out,indent=1))
for k,v in out.items():
 if k=='latest':
  for key,tail in v.items():print(key,tail[-1])
 elif k in ('last_roles','frame_stats','large_maps'):
  print(k);print(*v,sep='\n')
 else:print(k,v)
