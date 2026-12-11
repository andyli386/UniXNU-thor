#!/usr/bin/env python3
"""Measure one completed APFS capture for the named Darwin boot."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import runpy
import statistics
import uuid

def summary(values):
    return {'count':len(values),'total_us':sum(values),'median_us':statistics.median(values) if values else None,'max_us':max(values,default=None)}

def measure(root,boot):
    common=runpy.run_path(str(Path(__file__).resolve().parents[1]/'v204-freeze-repair-final/verify-captured-trial.py'))
    if (root/'capture.status').read_text().strip()!='0':
        raise ValueError('incomplete capture')
    lines,current,following=common['console'](root,common['records_for'](root),boot)
    if not current or set(current.values())!={boot} or following:
        raise ValueError('current capture does not match requested Darwin boot')
    copied,markers,scans,contacts={},{},{},defaultdict(dict)
    def add(items,key,val):
        if items.setdefault(key,val)!=val:
            raise ValueError('inconsistent duplicate at '+str(key))
    for at,line in lines:
        if line.startswith('PONG TOUCH FRAME: '):
            f=common['fields'](line)
            row=tuple(int(f[k]) for k in ('touch_us','enqueue_us','ready_us','start_us','done_us'))
            add(copied,int(f['swap']),row)
        elif m:=re.fullmatch(r'THOR PRESENT V206: recent-input frames on readiness=(\d+)',line):
            add(markers,at,int(m[1]))
        elif line.startswith('THOR SCANOUT V187: '):
            f=common['fields'](line)
            add(scans,int(f['at_us']),(f.get('state'),int(f['frame']),int(f['written'])))
        elif 'Pong Touch: edge ' in line:
            f=common['fields'](line)
            if f.get('sent')=='1' and f.get('type') in ('1','3'):
                add(contacts[int(f['contact'])],f['type'],tuple(int(f[k]) for k in ('event_us','x','y')))
    recent=[]
    for touch,enqueue,ready,shown,done in copied.values():
        if not 0<enqueue<=ready<=shown<=done:
            raise ValueError('invalid presenter ordering')
        if touch and touch<=ready and ready-touch<=90000:
            recent.append(shown-ready)
    horizontal=[]
    for edge in contacts.values():
        if '1' in edge and '3' in edge:
            (start,x,y),(end,xx,yy)=edge['1'],edge['3']
            if start<=end and abs(xx-x)>9000 and abs(xx-x)>abs(yy-y)*2:
                horizontal.append((start,end))
    windows=[]
    samples=sorted(scans.items())
    for (a,(sa,fa,wa)),(b,(sb,fb,wb)) in zip(samples,samples[1:]):
        if sa==sb=='sampled' and 490000<=b-a<=510000 and fb>=fa and wb>=wa and any(l<=b and h>=a for l,h in horizontal):
            windows.append({'start_us':a,'end_us':b,'scans':fb-fa,'writes':wb-wa})
    return {'boot':boot,'recent_input_present_counter_windows':len(markers),'recent_input_present_counter':sum(markers.values()),
            'recorded_receipts':len(copied),'recent_at_ready_us':summary(recent),'recent_with_positive_wait_us':summary([x for x in recent if x>0]),
            'horizontal_contacts_recorded':len(horizontal),'touch_overlapping_half_second_windows':windows}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture',type=Path);p.add_argument('boot',type=uuid.UUID)
    a=p.parse_args()
    print(json.dumps(measure(a.capture,str(a.boot).upper()),indent=2))
