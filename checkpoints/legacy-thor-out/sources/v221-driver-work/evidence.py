from pathlib import Path
import re,statistics,json
p=Path(__file__).resolve().parent
t=next(p.parent.glob('recovery-v220-history-20261124T064808*/v220-*/timeline.tsv'))
lines=[(int(parts[0]),parts[1]) for row in t.read_text(errors='replace').splitlines() if len(parts:=row.split('\t',1))==2 and parts[0].isdigit()]
role=re.compile(r'THOR APP ROLE V205: .*?pid=(\d+) foreground=([10]) name=(Weather|Shortcuts)$'); starts={};result={}
for ts,msg in lines:
 m=role.search(msg)
 if not m:continue
 pid,fg,name=m.groups()
 if fg=='1':starts[(pid,name)]=ts;continue
 key=(pid,name)
 if key not in starts:continue
 a=starts.pop(key);inner=[(x,y) for x,y in lines if a<=x<=ts]
 scans=[(x,dict(re.findall(r'(\w+)=([^ ]+)',y))) for x,y in inner if 'THOR SCANOUT V187:' in y]
 pairs=[((u,s),(v,d)) for (u,s),(v,d) in zip(scans,scans[1:]) if s.get('active')=='1' and d.get('active')=='1' and s.get('state')=='scanout-on' and d.get('state')=='scanout-on' and int(d['frame'])>int(s['frame']) and int(d['written'])>=int(s['written'])]
 snapshot={'pid':pid,'foreground_start_us':a,'foreground_end_us':ts,'scanout_samples':len(scans),'written_first_last':([int(scans[i][1]['written']) for i in (0,-1)] if scans else []),'sparse_color':[y for x,y in inner if 'PONG GPU COLOR:' in y],'receipted_slow_gpu':[y for x,y in inner if '[gpu slow]' in y]}
 result.setdefault(name,[]).append(snapshot)
(p/'build/v220-role-evidence.json').write_text(json.dumps(result,indent=2)+'\n')
for k,rs in result.items():
 for r in rs: print(k,r['pid'],r['foreground_start_us'],r['foreground_end_us'],r['written_first_last'],len(r['sparse_color']),len(r['receipted_slow_gpu']))
