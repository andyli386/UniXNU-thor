"""Verify this capture against a selected Thor release, and retain boot-scoped terminal events."""
from pathlib import Path
import argparse
import json
import re
import runpy

out = Path(__file__).resolve().parent.parent
p = argparse.ArgumentParser()
p.add_argument('capture', type=Path)
p.add_argument('release', type=Path)
args = p.parse_args()
cap = args.capture.resolve()
release = args.release.resolve()
m = json.loads((cap/'manifest.json').read_bytes())
assert (cap/'capture.status').read_text().strip() == '0' and m['verified_zero_writes']
build = json.loads((release/'unified-verification.json').read_bytes())
boot = m['volumes']['Data']['app_diagnostics_darwin_boot']
clock = runpy.run_path(str(out/'v206-cadence/console-clock.py'))
common = clock['common']
rows = common['records_for'](cap)
lines, latest, later = clock['console'](cap, rows, boot)
assert len(latest) == 2 and set(latest.values()) == {boot} and not later
assert all(any(marker in line for _,line in lines) for marker in ('THOR CPU V213:', 'THOR IPCRTR V213:'))
expected = {build['pool_path']+'/'+name: build['runtime'][name]['uuid'] for name in ('PongMetalBridge.dylib','libvulkan_freedreno.dylib')}
by_pid = {}
for snap in common['snapshots'](cap,rows,boot):
    if snap['role'] == 'backboardd':
        observed = by_pid.setdefault(snap['pid'], {})
        for image in snap['images']:
            if image['path'] in expected:
                observed[image['path']] = image['uuid'].upper()
matches = [pid for pid, observed in by_pid.items() if observed == expected]
assert matches, by_pid
journal = json.loads((cap/'freeze-evidence.json').read_bytes())
def when(line):
    return max([0] + [int(value) for value in re.findall(r'(?:event_us|sample_us)=(\d+)',line)])
events = [e for e in journal['events'] if e['boot'] == boot]
last = {role:max((e['line'] for e in events if e['role']==role),key=when) for role in {e['role'] for e in events}}
role_events = [e['line'] for e in events if e['role']=='runningboardd' and 'stage=app-transition' in e['line']]
print(json.dumps(dict(boot=boot,release=build['version'],sha256=build['image_sha256'],
    data_xid=m['volumes']['Data']['xid'],read_bytes=m['read_bytes'],read_only_verified=m['verified_zero_writes'],
    loaded_renderer_pids=matches,console_tail=lines[-1],events_per_boot=len(events),journal_last=last,
    last_role_event=max(role_events,key=when)),indent=2))
