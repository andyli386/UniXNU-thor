#!/usr/bin/env python3
"""Inspect focus-bound top-band observation counters for a recovered boot."""
import argparse
from pathlib import Path
import json,runpy,uuid

def evaluate(lines):
    foreground={};samples={};invalid=[]
    for _,line in lines:
        f=dict(p.split('=',1) for p in line.split() if '=' in p)
        if line.startswith('THOR APP ROLE V205:') and f['name']=='Photos' and f['foreground']=='1':
            foreground[(int(f['pid']),int(f['at_us'])//1000)]=int(f['at_us'])
        if not line.startswith('THOR PHOTO COPY V207: '):
            continue
        key=(int(f['pid']),int(f['foreground_ms']))
        slot=int(f['frame']);n=int(f['samples'])
        changed=int(f['source_changed']);mismatch=int(f['destination_mismatch'])
        if not (slot in (1,2,3,4,8,16,24,32,40,48,56,64) and n in (0,48) and 0<=changed<=n and 0<=mismatch<=n):
            invalid.append('invalid sample '+str((key,slot)));continue
        group=samples.setdefault(key,{})
        row=dict(swap=int(f['swap']),at_us=int(f['at_us']),mask=f['mask'],set=f['set'],sid=int(f['sid']),
                 stride=int(f['stride']),src=f['src'],dst=f['dst'],samples=n,
                 source_changed=changed,destination_mismatch=mismatch,seed_changed=int(f['seed_changed']))
        if group.setdefault(slot,row)!=row:invalid.append('inconsistent sample '+str((key,slot)))
    return {'sessions':[dict(pid=key[0],foreground_ms=key[1],observed_foreground_us=foreground.get(key),
                      sampled_frames=rows,eligible_frames=sum(bool(r['samples']) for r in rows.values()),
                      source_changed_frames=sum(r['source_changed']>0 for r in rows.values()),
                      mismatch_frames=sum(r['destination_mismatch']>0 for r in rows.values())) for key,rows in sorted(samples.items(),key=lambda i:i[0][1])],
            'focus_events':[dict(pid=k[0],at_us=v) for k,v in sorted(foreground.items(),key=lambda i:i[1])],
            'invalid':invalid}
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('capture',type=Path);ap.add_argument('boot',type=uuid.UUID)
    a=ap.parse_args()
    if (a.capture/'capture.status').read_text().strip()!='0':raise ValueError('incomplete capture')
    c=runpy.run_path(str(Path(__file__).resolve().parents[1]/'v204-freeze-repair-final/verify-captured-trial.py'))
    boot=str(a.boot).upper()
    lines,latest,later=c['console'](a.capture,c['records_for'](a.capture),boot)
    if set(latest.values())!={boot} or later:raise ValueError('requested Darwin boot not current')
    data=evaluate(lines)
    print(json.dumps(dict(boot=boot,**data),indent=2))
    if data['invalid']:raise SystemExit(3)
