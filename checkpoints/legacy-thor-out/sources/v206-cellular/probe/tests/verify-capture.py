from pathlib import Path
import runpy
base=Path(__file__).resolve().parents[2]
verify=runpy.run_path(str(base/'verify-probe.py'))['evaluate']
stamp=runpy.run_path(str(base.parent/'v206-cadence/console-clock.py'))['stamp_us']
lines=[
'THOR PAS4 PROBE: methods=1 fresh_stop=1 routes=1 rails=1 provider_absent=1',
'THOR PAS4 V187: state=submit cmd=5',
'THOR PAS4 V187: cmd=5 smc=0 service=0 accepted=1',
'THOR PAS4 SMP2P: phase=ready-wait host=0 stop=0 remote=0 inbound_word=0x2 fatal=0 ready=1',
'THOR PAS4 SMP2P: phase=ready-wait state=ready elapsed_ms=50 samples=3',
'THOR PAS4 PROBE: stop=assert rc=0',
'THOR PAS4 SMP2P: phase=probe-stop host=0 stop=1 remote=0 inbound_word=0xa fatal=0 stop_ack=1',
'THOR PAS4 PROBE: stop=clear rc=0',
'THOR PAS4 V187: state=submit cmd=6',
'THOR PAS4 V187: cmd=6 smc=0 service=0 accepted=1',
'THOR PAS4 PROBE: aoss-off=acked published=1',
'THOR PAS4 PROBE: final=shutdown-accepted-load-off rails=boot-retained']
def get(seq):return verify(enumerate(seq))
def substitute(a,b):return get([s.replace(a,b) for s in lines])
keys=['auth_confirmed','ready_observed','graceful_stop_confirmed','shutdown_confirmed','aoss_off_confirmed']
assert all(get(lines)[k] for k in keys)
for n,label in enumerate(['auth_confirmed','auth_confirmed','auth_confirmed','ready_observed','ready_observed','graceful_stop_confirmed','graceful_stop_confirmed','graceful_stop_confirmed','shutdown_confirmed','shutdown_confirmed','aoss_off_confirmed']):
    assert not get(lines[:n]+lines[n+1:])[label]
for old,new in [('stop_ack=1','stop_ack=0'),('inbound_word=0xa','inbound_word=2'),('stop=clear rc=0','stop=clear rc=-4')]:
    result=substitute(old,new);assert result['shutdown_and_aoss_off_confirmed'] and not result['graceful_stop_confirmed']
assert not substitute('smc=0 service=0','smc=0 service=-1')['shutdown_confirmed']
assert not substitute('aoss-off=acked','aoss-off=ack-timeout')['aoss_off_confirmed']
assert not substitute('published=1','published=0')['aoss_off_confirmed']
assert not substitute('0x2 fatal=0','0x3 fatal=1')['ready_observed']
t1,t2,t3=[stamp(s,n,19200000) for s,n in [(12,'998000'),(12,'1000890'),(13,'000010')]]
assert t1<t2<t3 and t2>12990000
out=verify([(0,lines[0]),(1,lines[1]),(1,lines[2])]);assert not out['auth_confirmed']
print('PASS positive sequence, partial capture, exact equal-time ambiguity, 7-digit console field rollover, independent STOP_ACK / SHUTDOWN / AOSS-off returns.')
