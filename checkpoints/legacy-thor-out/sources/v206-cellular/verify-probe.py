#!/usr/bin/env python3
"""Verify each stage of the one-shot Cape modem probe in a single captured Darwin boot."""
import argparse
import json
from pathlib import Path
import re
import runpy
import sys
from uuid import UUID

def evaluate(lines):
    events, staged, obs = [], [], {}
    def save(key, at, data):
        if key in obs:
            raise ValueError(f"more than one {key} in one-shot trial")
        obs[key] = dict(at_us=at, **data)
    def before(*keys):
        stages = [obs.get(k) for k in keys]
        return all(stages) and all(a['at_us'] < b['at_us'] for a,b in zip(stages,stages[1:]))
    def bit(f,name):
        if f.get(name) not in ('0','1'): return None
        return f[name]=='1'
    def as_int(f, name):
        try: return int(f[name],0)
        except (KeyError,ValueError): return None

    for at,line in lines:
        if line.startswith('THOR BCM V206:'):
            staged.append([at,line])
        if not line.startswith(('THOR PAS4 PROBE:','THOR PAS4 SMP2P:',
                                'THOR PAS4 V187: cmd=','THOR PAS4 V187: state=submit')):
            continue
        events.append([at,line])
        f=dict(re.findall(r'(?:^|\s)([\w-]+)=([^\s,]+)',line))
        if line.startswith('THOR PAS4 PROBE: methods='):
            keys=('methods','fresh_stop','routes','rails','provider_absent')
            save('admission',at,{'accepted':all(bit(f,k) is True for k in keys),'fields':f})
        if not obs.get('admission',{}).get('accepted'): continue
        if line.startswith('THOR PAS4 V187: state=submit') and f.get('cmd') in ('5','6'):
            save('auth_submit' if f['cmd']=='5' else 'shutdown_submit',at,{})
        if line.startswith('THOR PAS4 V187: cmd=') and f.get('cmd') in ('5','6'):
            save('auth' if f['cmd']=='5' else 'shutdown',at,
                 dict(smc=as_int(f,'smc'),service=as_int(f,'service'),accepted=bit(f,'accepted')))
        if f.get('phase') in ('ready-wait','probe-stop') and 'inbound_word' in f:
            word=as_int(f,'inbound_word')
            valid = f.get('host')=='0' and f.get('remote')=='0' and word is not None
            if f['phase']=='ready-wait' and valid and f.get('ready')=='1' and f.get('fatal')=='0' and f.get('stop')=='0' and word & 3 == 2:
                save('ready_bit',at,{'word':word})
            if f['phase']=='probe-stop':
                save('stop_sample',at,dict(valid=valid and f.get('stop')=='1',word=word,
                     ack=bit(f,'stop_ack'),fatal=bit(f,'fatal')))
        if f.get('phase')=='ready-wait' and 'state' in f:save('ready_wait',at,{'state':f['state']})
        if line.startswith('THOR PAS4 PROBE: stop=') and f.get('stop') in ('assert','clear'):
            save('stop_'+f['stop'],at,{'rc':as_int(f,'rc')})
        if line.startswith('THOR PAS4 PROBE: aoss-off='):
            save('load_off',at,{'result':f['aoss-off'],'published':bit(f,'published')})
        if line.startswith('THOR PAS4 PROBE: final='):save('terminal',at,{'state':f.get('final')})

    def secure_ok(what):
        rec=obs.get(what,{})
        return before('admission',what+'_submit',what) and rec.get('smc')==0 and rec.get('service')==0 and rec.get('accepted') is True
    auth=secure_ok('auth')
    ready=auth and before('auth','ready_bit','ready_wait') and obs['ready_wait']['state']=='ready'
    asserted=ready and before('ready_wait','stop_assert') and obs['stop_assert']['rc']==0
    sample=obs.get('stop_sample',{})
    ack=asserted and before('stop_assert','stop_sample') and sample.get('valid') and sample.get('fatal') is False and sample.get('ack') is True and sample['word']&9==8
    clear=asserted and before('stop_assert','stop_clear') and obs['stop_clear']['rc']==0
    shut=auth and secure_ok('shutdown') and before('auth','shutdown_submit')
    off=shut and before('shutdown','load_off') and obs['load_off']['result']=='acked' and obs['load_off']['published'] is True
    return dict(admission=obs.get('admission'), auth=obs.get('auth'), auth_confirmed=auth,
                ready_observed=ready, ready_wait=obs.get('ready_wait'),
                stop_assert=obs.get('stop_assert'), stop_ack_sample=sample or None, stop_ack_confirmed=bool(ack),
                stop_clear=obs.get('stop_clear'), stop_clear_confirmed=clear,
                shutdown=obs.get('shutdown'), shutdown_confirmed=shut,
                aoss_off=obs.get('load_off'), aoss_off_confirmed=off,
                shutdown_and_aoss_off_confirmed=shut and off, terminal=obs.get('terminal'),
                graceful_stop_confirmed=bool(ack and clear and before('stop_sample','stop_clear','shutdown_submit') and shut),
                time_units='microseconds since indicated boot from the recorded 19.2 MHz counter',
                staged_bcm=staged, probe_events=events, sim_and_network='not tested')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('recovery',type=Path);ap.add_argument('boot',type=UUID)
    args=ap.parse_args(); boot=str(args.boot).upper()
    root=Path(__file__).resolve().parents[1]
    clock=runpy.run_path(str(root/'v206-cadence/console-clock.py'))
    try:
        lines,current,later=clock['console'](args.recovery,clock['common']['records_for'](args.recovery),boot)
        report=evaluate(lines);report.update(boot=boot,current=current,following_sessions=later)
        print(json.dumps(report,indent=2))
        return 0 if report['ready_observed'] and report['shutdown_and_aoss_off_confirmed'] else 2
    except (ValueError,OSError,KeyError) as e:
        print(json.dumps(dict(boot=boot,error=str(e),verified=False),indent=2))
        return 2
if __name__=='__main__':sys.exit(main())
