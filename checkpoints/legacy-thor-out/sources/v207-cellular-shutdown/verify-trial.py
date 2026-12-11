#!/usr/bin/env python3
"""Validate the full series of secure shutdown responses in a single Thor trial."""
import argparse,json,re,runpy,sys
from pathlib import Path
from uuid import UUID
out=Path(__file__).resolve().parent.parent
base=runpy.run_path(str(out/'v206-cellular/verify-probe.py'))['evaluate']
clock=runpy.run_path(str(out/'v206-cadence/console-clock.py'))
submit='THOR PAS4 V187: state=submit cmd=6'
response=re.compile(r'^THOR PAS4 V187: cmd=6 smc=(-?\d+) service=(-?\d+) accepted=([01])$')
attempt=re.compile(r'^THOR PAS4 STOP V207: attempt=(\d+) direct=([01]) x0=(0x[0-9a-fA-F]+|0) x1=(0x[0-9a-fA-F]+|0) result=(confirmed|returned-refusal|unknown)$')
def verify(lines):
    clean=[]; attempts=[]; p=None
    for t,s in lines:
        if s==submit:
            if p is not None:raise ValueError('shutdown submit without prior completion and attempt record')
            if attempts and (attempts[-1]['result']!='returned-refusal' or t-attempts[-1]['end_us']<99000):
                raise ValueError('unauthorized or prematurely repeated shutdown')
            p={'submit_us':t,'submit':s}
        elif m:=response.fullmatch(s):
            if not p or 'return_us' in p or t<=p['submit_us']:raise ValueError('unmatched shutdown return')
            p.update(return_us=t,raw=int(m[1]),service=int(m[2]),accepted=m[3]=='1',reply=s)
        elif m:=attempt.fullmatch(s):
            if not p or 'return_us' not in p or t<=p['return_us']:raise ValueError('unmatched shutdown attempt record')
            n=int(m[1]);direct=m[2]=='1';x0=int(m[3],0);x1=int(m[4],0);result=m[5]
            if n!=len(attempts)+1 or n>51 or x0!=p['raw']%(1<<64) or x1!=p['service']%(1<<64):raise ValueError('sequence or raw return mismatch')
            if not x0 and not x1:expected='confirmed'
            elif direct and not x1 and x0 in (0xffcfffb8,0xffffffffffcfffb8):expected='returned-refusal'
            else:expected='unknown'
            if result!=expected or p['accepted']!=(result=='confirmed'):raise ValueError('result inconsistent with raw response')
            p.update(attempt=n,end_us=t,direct=direct,result=result)
            attempts.append(p);p=None
        else:clean.append((t,s))
    if attempts:
        last=attempts[-1]
        clean += [(last['submit_us'],last['submit']),(last['return_us'],last['reply'])]
    verdict=base(sorted(clean))
    recorded=attempts+([p] if p else [])
    if recorded:
        auth=verdict['auth']
        if not verdict['auth_confirmed'] or recorded[0]['submit_us']<=auth['at_us']:
            raise ValueError('shutdown sequence precedes verified ownership')
    off=verdict['aoss_off']
    if off and (p or not attempts or attempts[-1]['result']!='confirmed' or off['at_us']<=attempts[-1]['end_us']):
        raise ValueError('AOSS off without a preceding complete and successful shutdown')
    verdict['shutdown_attempts']=[{k:v for k,v in a.items() if k not in ('submit','reply')} for a in attempts]
    verdict['pending_shutdown_attempt']=p
    if p:
        verdict['shutdown_confirmed']=verdict['aoss_off_confirmed']=verdict['shutdown_and_aoss_off_confirmed']=False
    return verdict
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('recovery',type=Path);ap.add_argument('boot',type=UUID)
    a=ap.parse_args();u=str(a.boot).upper()
    try:
        ls,latest,later=clock['console'](a.recovery,clock['common']['records_for'](a.recovery),u)
        r=verify(ls);r.update(boot=u,current=latest,following_sessions=later)
        print(json.dumps(r,indent=2))
        return 0 if r['ready_observed'] and r['shutdown_and_aoss_off_confirmed'] else 2
    except (ValueError,OSError,KeyError) as e:print(json.dumps(dict(error=str(e),verified=False)));return 2
if __name__=='__main__':sys.exit(main())
