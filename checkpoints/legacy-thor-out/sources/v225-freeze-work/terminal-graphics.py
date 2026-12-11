"""Report the terminal display evidence for one Recovery-corroborated Darwin boot."""
from pathlib import Path
import argparse, json, re
from uuid import UUID

def fields(line):
    return dict(re.findall(r'(?<!\w)([a-z][a-z0-9_]*)=([^\s]+)', line))

def report(cap, release, boot):
    stamp = str(UUID(boot)).upper()
    assert (cap/'capture.status').read_text().strip() == '0'
    assert json.loads((cap/'manifest.json').read_text())['verified_zero_writes']
    history = json.loads((cap/'console-history.json').read_text())
    assert stamp in history['corroborated_v'+str(release)]
    folder = cap/f'v{release}-{stamp}'
    kernel = [(int(t), l) for row in (folder/'timeline.tsv').read_text().splitlines() for t,l in [row.split('\t',1)]]
    audit = json.loads((folder/'freeze-evidence.json').read_text())
    assert audit['requested_darwin_boot'] == stamp
    events = [dict(fields(e['line']),journal_role=e['role']) for e in audit['events'] if e['boot']==stamp]
    def last(text):
        series = [(t,s) for t,s in kernel if text in s]
        return dict(count=len(series),last=series[-1] if series else None)
    last_touch = next((fields(s) for t,s in reversed(kernel) if 'Pong Touch: edge' in s and ' type=3 ' in s),{})
    contact = last_touch.get('contact')
    event = last_touch.get('event_us')
    matching = [e for e in events if e.get('event_us') == event]
    points = [(int(e['scan_us']),int(e['frame']),int(e['enq']),int(e['written']))
        for e in matching if 'scan_us' in e and e.get('contact') == contact and 'written' in e]
    points = sorted(set(points))
    deltas = []
    for (at,a,enq0,w0),(bt,b,enq1,w1) in zip(points,points[1:]):
        if bt > at and b >= a:
            deltas.append(dict(start_us=at,end_us=bt,scan_hz=round((b-a)*1e6/(bt-at),3),
                software_writes=w1-w0,software_enqueues=enq1-enq0))
    records = {}
    for name,term in [('hardware_refresh','THOR DSI 120: hardware'),('panel','THOR SCANOUT V187:'),
                      ('fingerprint','PONG TOUCH FRAME:'),('gpu','THOR GPU V183: owner=backboardd'),
                      ('surface','MiniIOSurface: ownership'),('writer','PONG FRAME READY:'),
                      ('reclaim','THOR SURFACE RECLAIM V224:'),('settings','PONG SETTINGS[')]:
        records[name]=last(term)
    snapshots=[]
    for f,meta in audit['files'].items():
        s=meta.get('snapshot',{})
        if s.get('state')!='complete' or s.get('boot')!=stamp or str(s['event'])!=event: continue
        text=(cap/'Data'/f).read_bytes()[:meta['recovery_eof']].decode('utf-8','replace').splitlines()
        main=next((l for l in text if l.startswith('THREAD i=0 ')),None)
        done=next((e for e in matching if e['journal_role']==s['role'] and e.get('stage')=='stack-complete' and e.get('reason')==str(s['reason'])),{})
        snapshots.append(dict(role=s['role'],path=f,threads=s['thread_rows'],main_record=main,complete_us=done.get('sample_us'),main_stamp=done.get('main_v1')))
    return dict(boot=stamp,kernel_end_us=kernel[-1][0],last_touch=last_touch,
        terminal_samples=points,terminal_deltas=deltas,terminal_journal=matching,stacks=snapshots,
        records=records,watch=[s for _,s in kernel if 'PONG FB V181 WATCH: phase=' in s],
        surface_backing=[s for _,s in kernel if 'THOR SCANOUT BACKING V224:' in s],
        fault_lines=[s for _,s in kernel if re.search(r'panic\(cpu|GPU HANG|GPU FAULT|SMMU FAULT|ring timeout|fence timeout|watchdog timeout',s,re.I)],
        salvage_events=len(audit['salvage_events']))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture',type=Path);parser.add_argument('release',type=int);parser.add_argument('boot',type=UUID)
    a=parser.parse_args()
    print(json.dumps(report(a.capture,a.release,str(a.boot)),indent=2))
