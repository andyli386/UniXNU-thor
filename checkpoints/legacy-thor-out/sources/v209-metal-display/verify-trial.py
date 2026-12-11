#!/usr/bin/env python3
"""Attribute a recovered v209 hardware compositor boot with per-process renderer, foreground and fence evidence."""
import argparse, json, re, runpy, sys, uuid
from pathlib import Path
root=Path(__file__).resolve().parent
common=runpy.run_path(str(root.parent/'v204-freeze-repair-final/verify-captured-trial.py'))
apps=runpy.run_path(str(root.parent/'v205-software-display/verify-software-trial.py'))
console=runpy.run_path(str(root.parent/'v206-cadence/console-clock.py'))['console']
photo=runpy.run_path(str(root.parent/'v207-present/measure-photos.py'))['evaluate']
def verify(capture,boot):
    build=json.loads((root/'BUILD-hardware.json').read_bytes())
    expected={build['pool_path']+'/'+n:build['runtime'][n]['uuid'] for n in ('PongMetalBridge.dylib','libvulkan_freedreno.dylib')}
    if (build['version']!=209 or build['parent_sha256']!='9ccd37db92bdc3b8751afe3ba4a095fdbae1e88ec95661d7d0bc643c5a897266' or build['source']['bridge']['sha256']!=build['runtime']['PongMetalBridge.dylib']['sha256'] or not build['pool_path'].startswith('/private/var/thor-metal-pool-v209-')):
        raise ValueError('unexpected v209 image receipt')
    if (capture/'capture.status').read_text().strip()!='0':
        raise ValueError('incomplete recovery acquisition')
    rows=common['records_for'](capture)
    lines,current,following=console(capture,rows,boot)
    disp,cell,terminal,diag=common['timeline'](lines)
    mismatches=[];missing=[];photos=photo(lines)
    if not current or not lines:missing.append('current console')
    if current and (set(current.values())!={boot} or following):mismatches.append('different latest boot')
    if diag and diag!=[205]:mismatches.append('diagnostic version')
    if not diag:missing.append('diagnostic version')
    stacks=common['snapshots'](capture,rows,boot)
    apps['app_stacks_and_raster'](capture,rows,boot,stacks)
    transitions=[];images=apps['image_journal'](capture,rows,boot,transitions)
    seen={}
    def loaded(role,pid,path,uid):
        if role!='backboardd':return
        if expected.get(path)!=uid:mismatches.append('unexpected loaded renderer '+path+' '+uid)
        seen.setdefault(pid,{})[path]=uid
    for stack in stacks:
        for im in stack['images']:loaded(stack['role'],stack['pid'],im['path'],im['uuid'].upper())
    for role,pid,line in images:
        m=common['IMAGE'].fullmatch(line)
        if m and int(m[1],16) and int(m[2],16):loaded(role,pid,m[4],m[3].upper())
    matched_pids=sorted(pid for pid,ims in seen.items() if ims==expected)
    if not matched_pids:missing.append('both v209 signed renderers in same backboardd process')
    staged=set();receipts={};fences={}
    for t,line in lines:
        f=common['fields'](line)
        if line.startswith(('THOR METAL POOL: staged ','THOR TURNIP V162: staged ')):
            p=line.split()[4]
            staged.add(p)
            if p not in expected:mismatches.append('unexpected staged renderer '+p)
        if 'software compositor selected' in line:mismatches.append('software compositor selected')
        if 'THOR GPU V183: owner=backboardd ' in line:
            p=int(f.get('last_pid','0'),0); v=int(f.get('last_fence','0'),0)
            if p and v:fences[p]=max(fences.get(p,0),v)
        if line.startswith('PONG GPU VERIFIED:') and 'completed_fence' in f and 'pid' in f:
            p=int(f['pid'],0);v=int(f['completed_fence'],0)
            if p and v:fences[p]=max(fences.get(p,0),v)
        for name,token in [('cpu_copy','PONG SCANOUT: native CPU vector copy active'),('bcm','THOR BCM V206: phase=auth-gate'),('gpu_published','PONG METAL: NativeAdreno complete runtime publication status=0x0'),('focus_staged','THOR CONSOLE V205: staged /private/var/thor-console-v208/libpong-console-v205.dylib bytes=106704')]:
            if token in line:receipts[name]=[t,line]
    if staged!=set(expected):missing.append('both v209 renderer staging receipts')
    if not set(matched_pids)&fences.keys():missing.append('positive GPU fence for renderer-matched backboardd PID')
    if any('THOR PAS4 PROBE: methods=' in line or 'THOR SW V208: backboardd CA_DISABLE_ASYNCHRONOUS=1 at exec' in line for _,line in lines):mismatches.append('unexpected cellular trial or software LayerHost policy')
    for item in ['cpu_copy','bcm','gpu_published','focus_staged']:
        if item not in receipts:missing.append(item)
    if photos['invalid']:mismatches.extend(photos['invalid'])
    result=dict(boot=boot,current_console_boots=current,following_boots=following,diagnostic_versions=diag,
        mode='hardware-cpu-display',image_sha256=build['image_sha256'],expected=expected,staged=sorted(staged),
        matched_backboardd_pids=matched_pids,backboardd_images=seen,positive_fences=fences,receipts=receipts,
        foreground_transitions=transitions,photos=photos,display=disp,cellular=cell,terminal=terminal,
        missing=sorted(set(missing)),mismatches=sorted(set(mismatches)),visual_result='unverified')
    result['status']='mismatch' if mismatches else 'incomplete' if missing else 'matched'
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('darwin_boot',type=uuid.UUID)
    a=p.parse_args()
    try:result=verify(a.capture,str(a.darwin_boot).upper())
    except (ValueError,KeyError,OSError,TypeError) as err:result={'status':'incomplete','error':str(err)}
    print(json.dumps(result,indent=2,ensure_ascii=False));sys.exit({'matched':0,'incomplete':2,'mismatch':3}[result['status']])
