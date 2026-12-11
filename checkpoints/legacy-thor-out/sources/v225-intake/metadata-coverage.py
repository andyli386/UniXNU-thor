"""Identify which captured inodes actually changed between v223 and v224."""
from pathlib import Path
import json
out=Path(__file__).resolve().parent.parent
roots=[out/'recovery-v223-history-20261124T085913Z.Ob2ceO',out/'recovery-v224-history-20261124T092856Z.63Imdq']
vs=[json.loads((r/'manifest.json').read_bytes())['volumes']['Data'] for r in roots]
def indexed(v):
    return {e['path']:e for group in ('files','extra_files','app_diagnostics_files','freeze_files') for e in v[group] if e.get('sha256')}
a,b=map(indexed,vs)
changes=[dict(path=k,mtime_ns=v.get('mtime_ns'),size=v.get('bytes'),previous=bool(a.get(k)))
         for k,v in b.items() if v['sha256']!=a.get(k,{}).get('sha256')]
changes.sort(key=lambda e:e['mtime_ns'] or 0,reverse=True)
report=dict(v224=roots[1].name,changed=changes,unattributed_newer=[e for e in changes if (e["mtime_ns"] or 0)>97000000000])
(out/'v225-intake/changed-metadata.json').write_text(json.dumps(report,indent=2)+'\n')
print('all changed',len(changes),'over 97s',len(report['unattributed_newer']))
for e in changes[:23]:print(round((e['mtime_ns'] or 0)/1e9,3),e['path'])
