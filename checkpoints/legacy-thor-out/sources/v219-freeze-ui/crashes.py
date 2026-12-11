import json,runpy,sys
from pathlib import Path
p=Path(__file__).resolve().parent
curr=Path(sys.argv[1]).resolve()
prev=(p.parent/'recovery-v210-app-20261124T041720Z.GQ2sDZ').resolve()
com=runpy.run_path('v204-freeze-repair-final/verify-captured-trial.py')
def selected(d):
 m=json.loads((d/'manifest.json').read_bytes())['volumes']['Data']
 return m,{r['path']:r for r in m['app_diagnostics_files'] if 'sha256' in r and any(x in r['path'] for x in ('CrashReporter/','DiagnosticReports/'))}
a,x=selected(prev);b,y=selected(curr)
assert a['xid']<b['xid'] and a['app_diagnostics_darwin_boot']!=b['app_diagnostics_darwin_boot']
print('data XID and stored report count',a['xid'],len(x),b['xid'],len(y))
out=[]
for name,row in y.items():
 before=x.get(name)
 if before and (before['sha256'],before['inode'])==(row['sha256'],row['inode']):continue
 d=com['recovered'](curr,row);first,_,rest=d.partition(b'\n');r=dict(report=name,bytes_copied=len(d),mtime_seconds=row['mtime_ns']/1e9)
 try:r['header']={k:v for k,v in json.loads(first).items() if k in ('bug_type','incident_id','app_name')}
 except ValueError:pass
 try:
  obj=json.loads(rest)
  r['report_meta']={k:v for k,v in obj.items() if k.lower() in ('procname','pid','bootsessionuuid','uptime','largestprocess','reason','bug_type','procrole','exception','termination','timestamp')}
  if obj.get('processes'):r['jetsam_victims']=[{k:q.get(k) for k in ('name','pid','reason','states','rpages')} for q in obj['processes'] if q.get('reason')]
 except ValueError:r['incomplete']=True
 out.append(r)
print('added or changed',len(out))
print(json.dumps(out,indent=1))
