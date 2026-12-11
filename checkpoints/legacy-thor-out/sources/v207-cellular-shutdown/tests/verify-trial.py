import runpy
from pathlib import Path
root=Path(__file__).resolve().parents[1]
test=runpy.run_path(str(root/'verify-trial.py'))['verify']
lines=[
'THOR PAS4 PROBE: methods=1 fresh_stop=1 routes=1 rails=1 provider_absent=1',
'THOR PAS4 V187: state=submit cmd=5',
'THOR PAS4 V187: cmd=5 smc=0 service=0 accepted=1',
'THOR PAS4 SMP2P: phase=ready-wait host=0 stop=0 remote=0 inbound_word=0x6 ready=1 fatal=0',
'THOR PAS4 SMP2P: phase=ready-wait state=ready',
'THOR PAS4 V187: state=submit cmd=6','THOR PAS4 V187: cmd=6 smc=4291821496 service=0 accepted=0',
'THOR PAS4 STOP V207: attempt=1 direct=1 x0=0xffcfffb8 x1=0 result=returned-refusal',
'THOR PAS4 V187: state=submit cmd=6','THOR PAS4 V187: cmd=6 smc=0 service=0 accepted=1',
'THOR PAS4 STOP V207: attempt=2 direct=1 x0=0 x1=0 result=confirmed',
'THOR PAS4 PROBE: aoss-off=acked published=1']
def samples(seq):return [(100000*i,s) for i,s in enumerate(seq)]
r=test(samples(lines));assert r['ready_observed'] and r['shutdown_confirmed'] and r['aoss_off_confirmed'] and not r['stop_ack_confirmed']
for n in (0,1,7,9,10,11):
    r=test(samples(lines[:n]));assert not r['shutdown_and_aoss_off_confirmed']
for a,b in [('result=returned-refusal','result=unknown'),('attempt=2','attempt=3'),('x0=0xffcfffb8','x0=0x12'),('direct=1 x0=0xff','direct=0 x0=0xff')]:
    try:test(samples([s.replace(a,b) for s in lines]));raise AssertionError('unexpected acceptance')
    except ValueError:pass
# Valid final receipts cannot mask an earlier submission before the ownership
# result, or an off message arriving while secure shutdown was in flight.
for seq in (lines[5:8]+lines[:5]+lines[8:], lines[:10]+[lines[-1],lines[10]]):
    try:test(samples(seq));raise AssertionError('inconsistent cross-stage ownership')
    except ValueError:pass
print('PASS retry transitions, truncation, exact returns, phase separation, incorrect sequences and wrong-origin refusal')
