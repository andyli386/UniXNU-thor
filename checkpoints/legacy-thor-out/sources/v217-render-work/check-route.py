"""Validate live renderer identity, completed fences and exec policy in one saved boot."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import runpy
from uuid import UUID

p=Path(__file__).resolve().parents[1]
old=runpy.run_path(str(p/'v205-software-display/verify-software-trial.py'))
reader=old['common']
clock=runpy.run_path(str(p/'v206-cadence/console-clock.py'))
policy="THOR LAYERHOST V217: hardware backboardd CA_DISABLE_ASYNCHRONOUS=1 at exec"

def check(lines, current, following, stacks, records, expected, pool, boot):
    assert len(current)==2 and set(current.values())=={boot} and not following
    identities=defaultdict(dict)
    for s in stacks:
        if s['role']=='backboardd':
            for image in s['images']:
                identities[s['pid']][image['path']]=image['uuid'].upper()
    for role,pid,line in records:
        m=reader['IMAGE'].fullmatch(line)
        if role=='backboardd' and m and int(m[1],16) and int(m[2],16):
            identities[pid][m[4]]=m[3].upper()
    fences=defaultdict(set)
    for t,line in lines:
        for pid,fence in re.findall(r'PONG GPU VERIFIED: backboardd pid=(\d+) completed_fence=(\d+)',line):
            if int(fence)>0:
                fences[int(pid)].add(int(fence))
    pair=lambda images: all(images.get(pool+'/'+name)==spec for name,spec in expected.items())
    live=sorted(pid for pid,images in identities.items() if pair(images) and fences[pid])
    have=lambda marker: [t for t,line in lines if marker in line]
    result=dict(boot=boot,hardware_processes_with_both_images_and_a_completed_fence=live,
                completed_fence_ids={pid:len(fences[pid]) for pid in live},
                policy_at_exec_us=have(policy),
                native_size_refresh=bool(have('software refresh 120 Hz, workspace=1440x3200 retained panel=1440x3200')),
                cpu_copy=bool(have('PONG SCANOUT: native CPU vector copy active')),
                software_route=bool(have('THOR UI V205: software compositor selected')),
                stock_retry=bool(have('THOR METAL POOL: backboardd retry uses stock bridge path')))
    result['verified']=bool(live and result['policy_at_exec_us'] and result['native_size_refresh'] and result['cpu_copy']
                            and not result['software_route'] and not result['stock_retry'])
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture',type=Path)
    parser.add_argument('boot',type=UUID)
    parser.add_argument('--test-observer',action='store_true',help='also test the checker against a deliberately synthetic added marker')
    args=parser.parse_args()
    boot=str(args.boot).upper()
    manifest=json.loads((args.capture/'manifest.json').read_bytes())
    assert manifest['verified_zero_writes'] and manifest['volumes']['Data']['app_diagnostics_darwin_boot']==boot
    rows=reader['records_for'](args.capture)
    lines,current,following=clock['console'](args.capture,rows,boot)
    stacks=reader['snapshots'](args.capture,rows,boot)
    reports=old['image_journal'](args.capture,rows,boot)
    base=json.loads((p/'v216-unified/unified-verification.json').read_bytes())
    expect={n:base['runtime'][n]['uuid'] for n in ('PongMetalBridge.dylib','libvulkan_freedreno.dylib')}
    inputs=(current,following,stacks,reports,expect,base['pool_path'],boot)
    result=check(lines,*inputs)
    if args.test_observer:
        trial=check([*lines,(lines[0][0],policy)],*inputs)
        assert not result['verified'] and trial['verified']==bool(result['hardware_processes_with_both_images_and_a_completed_fence'] and not result['software_route'])
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
