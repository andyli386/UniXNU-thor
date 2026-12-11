#!/usr/bin/env python3
"""Report same-boot, read-only AP/MSS GLINK evidence in the signed PAS trial."""
import argparse,json,re,runpy,sys
from pathlib import Path
from uuid import UUID
out=Path(__file__).resolve().parent.parent
clock=runpy.run_path(str(out/'v206-cadence/console-clock.py'))
verify=runpy.run_path(str(out/'v207-cellular-shutdown/verify-trial.py'))['verify']
def fields(line):return dict(re.findall(r'\b(\w+)=([^ ]+)',line))
def decode(lines,pas):
    prefix='THOR MSS GLINK OBS: '
    notes=[fields(s) for t,s in lines if s.startswith(prefix)]
    if not notes:return dict(capture='no-observer-markers')
    summary=notes.pop()
    if 'worker' not in summary or any('phase' not in row for row in notes):raise ValueError('truncated or duplicate observer summary')
    if not notes or notes[0]['phase']!='pre-auth':raise ValueError('missing baseline sample')
    n=int(summary['live_samples']);worker=int(summary['worker'])
    if n not in (0,1,2) or len(notes)!=1+n or worker not in (0,1) or (n and not worker):raise ValueError('inconsistent observation count')
    ticks=0;last_phase=0;records=[]
    for i,row in enumerate(notes):
        stage={'pre-auth':0,'ready':1,'stop-path':2}[row['phase']]
        tick=int(row['ticks']);rc=int(row['rc'])
        if tick<=ticks or stage<last_phase or (i and stage==0):raise ValueError('ambiguous observation epoch')
        ticks,last_phase=tick,stage
        sample=dict(phase=row['phase'],ticks=tick,rc=rc);records.append(sample)
        if rc:continue
        for f in ('present','part_off','part_size','desc_off','rx_off','tx_head','tx_tail','rx_head','rx_tail','version_seen','version','features','ipcrtr_open_request','remote_cid'):
            sample[f]=int(row[f],0)
        sample['sizes']=[int(x) for x in row['sizes'].split('/')]
        if len(sample['sizes'])!=3:raise ValueError('invalid item sizes')
        if not sample['present']&1 and any(sample[f] for f in ('desc_off','rx_head','rx_tail','version_seen','ipcrtr_open_request')):raise ValueError('RX fields without descriptor')
        if not sample['present']&4 and (sample['rx_off'] or sample['version_seen'] or sample['ipcrtr_open_request']):raise ValueError('decoded RX without remote FIFO')
    if n and not (pas['auth_confirmed'] and pas['ready_observed']):raise ValueError('live snapshots without signed READY receipt')
    def identity(rec):
        if rec['rc'] or rec['present']&5!=5:return None
        return (rec['part_off'],rec['part_size'],rec['desc_off'],rec['sizes'][0],rec['rx_off'],rec['sizes'][2])
    valid=[r for r in records if not r['rc']]
    changes=[]
    for a,b in zip(records,records[1:]):
        ident=identity(a)
        if ident and ident==identity(b) and a['rx_head']!=b['rx_head']:
            changes.append(dict(from_ticks=a['ticks'],to_ticks=b['ticks'],from_phase=a['phase'],to_phase=b['phase'],previous_head=a['rx_head'],current_head=b['rx_head']))
    return dict(capture='observed',worker_started=bool(worker),signed_ready=pas['ready_observed'],samples=records,
                live_samples=n,remote_head_changes=changes,
                inbound_version_frames=[r['ticks'] for r in valid if r['phase']!='pre-auth' and r['version_seen']],
                inbound_ipcrtr_open_requests=[r['ticks'] for r in valid if r['phase']!='pre-auth' and r['ipcrtr_open_request']],
                channel_establishment='not observed',network_registration='not observed')
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('recovery',type=Path);p.add_argument('boot',type=UUID);a=p.parse_args()
    u=str(a.boot).upper()
    try:
        lines,_,_=clock['console'](a.recovery,clock['common']['records_for'](a.recovery),u)
        if not any(s.startswith('THOR MSS GLINK OBS:') for _,s in lines):
            result=dict(capture='no-observer-markers')
        else:result=decode(lines,verify(lines))
        result['boot']=u;print(json.dumps(result,indent=2));return 0
    except (KeyError,ValueError,OSError) as e:print(json.dumps(dict(boot=u,error=str(e))));return 2
if __name__=='__main__':sys.exit(main())
