"""Correlate recovered framebuffer, loaded GPU images and modem evidence to one boot."""
from pathlib import Path
import json
import runpy
import re

here=Path(__file__).resolve().parent
out=here.parent
capture=out/'recovery-v210-app-20261123T114141Z.JlhN1D'
clock=runpy.run_path(str(out/'v206-cadence/console-clock.py'))
common=clock['common']
apps=runpy.run_path(str(out/'v205-software-display/verify-software-trial.py'))
build=json.loads((out/'v212-integrated/unified-verification.json').read_text())
boot=json.loads((capture/'manifest.json').read_text())['volumes']['Data']['app_diagnostics_darwin_boot']
assert (capture/'capture.status').read_text().strip()=='0'
rows=common['records_for'](capture)
lines,latest,later=clock['console'](capture,rows,boot)
assert len(latest)==2 and set(latest.values())=={boot} and not later
want={build['pool_path']+'/'+name:build['runtime'][name]['uuid'] for name in ('PongMetalBridge.dylib','libvulkan_freedreno.dylib')}
transitions=[];loaded={}
for role,pid,line in apps['image_journal'](capture,rows,boot,transitions):
    m=common['IMAGE'].fullmatch(line)
    if role=='backboardd' and m and all(int(m[i],16) for i in (1,2)) and m[4] in want:
        loaded.setdefault(pid,{})[m[4]]=m[3].upper()
stacks=common['snapshots'](capture,rows,boot)
for snap in stacks:
    if snap['role']=='backboardd':
        for image in snap['images']:
            if image['path'] in want:
                loaded.setdefault(snap['pid'],{})[image['path']]=image['uuid'].upper()
matched=[pid for pid,observed in loaded.items() if observed==want]
fences={}
for _,line in lines:
    if line.startswith('THOR GPU V183: owner=backboardd '):
        kv=common['fields'](line); pid=int(kv.get('last_pid','0'),0)
        fence=int(kv.get('last_fence','0'),0)
        if pid and fence: fences[pid]=max(fences.get(pid,0),fence)
stages={msg.split()[4] for _,msg in lines if msg.startswith(('THOR METAL POOL: staged ','THOR TURNIP V162: staged '))}
report={'boot':boot,'checked_build':build['image_sha256'],'latest_consoles':latest,'staged_expected':stages==set(want),
        'loaded':loaded,'matching_renderer_pids':matched,'positive_fences':fences,'diag_stack_samples':len(stacks),
        'motion_cpu':[(t,msg) for t,msg in lines if msg.startswith('THOR CPU V211:')], 'role_transitions':transitions}
(here/'runtime-evidence.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:report[k] for k in ('boot','staged_expected','matching_renderer_pids','positive_fences','diag_stack_samples')},indent=2))
