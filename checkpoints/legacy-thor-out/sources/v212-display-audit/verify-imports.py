from pathlib import Path
import json,runpy,re
p=Path(__file__).resolve().parent
c=runpy.run_path(str(p/'console-summary.py'))
field=c['reader']['common']['fields']
mapped=[];bridge=[];enroll=[]
for t,line in c['lines']:
    f=field(line)
    if line.startswith('PONG GPU LARGE IMPORT:') and f.get('pid')=='41':
        mapped.append((t,int(f['host'],0),int(f['bytes']),int(f['handle']),int(f['iova'],0)))
    elif line.startswith('PONG GPU FULLSCREEN ENROLL:') and f['pid']=='41':
        enroll.append((int(f['bytes']),int(f['exact']),int(f['method'])))
    elif line.startswith('PONG GPU[41]:') and 'handoff surface import' in line:
        bridge.append((t,int(f['host_va'],0),int(f['bytes']),int(f['sid']),int(f['row'])))
pairs=[]
for t,host,n,sid,row in bridge:
    choices=[m for m in mapped if m[1:3]==(host,n) and 0<=t-m[0]<=100000]
    if len(choices)==1:
        m=choices[0]
        pairs.append(dict(sid=sid,row=row,bytes=n,host=hex(host),delta_us=t-m[0],handle=m[3]))
report={'boot':c['uuid'],'bridge_records':len(bridge),'kernel_map_records':len(mapped),'matching_unique_same_process_address_size_prior_100ms':pairs,'enroll_padded':sum(n==5888*3200 for n,e,m in enroll),'enroll_packed_exact':sum(n==5760*3200 and e for n,e,m in enroll)}
print(json.dumps(report,indent=2))
