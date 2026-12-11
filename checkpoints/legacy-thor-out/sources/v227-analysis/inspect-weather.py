"""Read one boot-attributed APFS capture and characterize the Weather presentations."""
import argparse
import collections
import json
from pathlib import Path
import re
import runpy

root = Path(__file__).resolve().parent.parent
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('capture', type=Path)
p.add_argument('release', type=int)
a = p.parse_args()
c = a.capture.resolve()
manifest = json.loads((c / 'manifest.json').read_bytes())
assert (c / 'capture.status').read_text().strip() == '0' and manifest['verified_zero_writes']
inv = runpy.run_path(str(c / 'history.py'))['inventory'](c, manifest['volumes']['Data']['files'])
ids = inv['corroborated_v' + str(a.release)]
assert ids, 'no matching boot'
boot = ids[-1]
folder = c / ('v%d-%s' % (a.release, boot))
rows = [(int(t), m) for t,m in (v.split('\t',1) for v in (folder/'timeline.tsv').read_text().splitlines() if '\t' in v)]
role = re.compile(r'THOR APP ROLE V205: at_us=(\d+) pid=(\d+) foreground=([01]) name=([^ ]+)$')
tokens = re.compile(r'(\w+)=([^ ]+)')
def fields(s): return dict(tokens.findall(s))
roles = [(t,int(r[2]),int(r[3]),r[4]) for t,m in rows if (r:=role.fullmatch(m))]
weather_roles = [r for r in roles if r[3]=='Weather']
pids = {r[1] for r in weather_roles}
scans = [(t,fields(m)) for t,m in rows if m.startswith('THOR SCANOUT V187:')]
journal = json.loads((folder/'freeze-evidence.json').read_text())
latest = {}
for ev in journal['events']:
    d=fields(ev['line']); t=int(d.get('sample_us','0')); k=(ev['role'],ev['pid']);
    if t > latest.get(k,{}).get('t',-1): latest[k]={'t':t,'line':ev['line'],'role':ev['role'],'pid':ev['pid']}
weather = []
for i,(t,pid,fg,_) in enumerate(weather_roles):
    if not fg: continue
    end=next((q for q,p,x,n in weather_roles[i+1:] if p==pid and not x),None)
    limit=end if end is not None else rows[-1][0]
    sample=[(q,f) for q,f in scans if t<=q<=limit]
    writes=[int(f['written']) for q,f in sample]
    changed=[q for (q,f),(q0,f0) in zip(sample[1:],sample) if int(f['written'])>int(f0['written'])]
    marks=[(q,m) for q,m in rows if t<=q<=limit and ('PONG GPU COLOR:' in m or 'packed-default' in m or re.search(r'\b(faulted|timeout=1|panic\(cpu|GPU fault)\b',m,re.I))]
    weather.append({'pid':pid,'foreground_us':t,'background_us':end,'sampled_to_us':limit,'states':dict(collections.Counter(f['state'] for q,f in sample)),'writes_first_last':([writes[0],writes[-1]] if writes else []),'last_write_progress_us':changed[-1] if changed else None,'touched_until_us':max((int(f['touch_us']) for q,f in sample),default=None),'last_presenter_records':sample[-4:],'marks':marks[-20:]})
last_stacks=[]
for rel,r in journal['files'].items():
    s=r.get('snapshot',{})
    if s.get('state')=='complete' and s.get('requested_boot'):last_stacks.append({'path':rel,**s})
last_stacks.sort(key=lambda s: int(s['event']),reverse=True)
radios = [(t,m) for t,m in rows if m.startswith(('THOR LOCATOR', 'THOR PAS1','THOR ADSP FW','THOR BATTERY','THOR WLAN V226','THOR UIM')) and 'frame=' not in m]
print(json.dumps({'release':a.release,'boot':boot,'rows':len(rows),'range_us':[rows[0][0],rows[-1][0]],'app_roles_tail':roles[-18:], 'weather':weather,'latest_journal':list(latest.values()),'stack_by_event_tail':last_stacks[:8],'journal_and_salvage_counts':[len(journal['events']),len(journal['salvage_events'])],'radio_battery_lines':radios,'last_presenters':scans[-4:]},indent=2))
