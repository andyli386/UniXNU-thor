import runpy
from pathlib import Path
w=Path(__file__).resolve().parent
r=runpy.run_path(str(w/'report-governor.py'))
line="THOR CPU V224: touch_us=256000 first_us=256000 last_us=488000 n=18 fast=13 load=0/100/0 initial_khz=300000/300000/300000 peak_khz=300000/2496000/300000 min_cap_khz=1804800/1920000/2995200"
def samp(*l):
    return r['receipts'](enumerate(l))
parsed=samp(line,line)
assert len(parsed)==1 and samp('PONG INPUT[4]')=={}
assert parsed[256000]['max_cpu_busy_percent']==[0,100,0]
general=[dict(pid=12,tid=3,up_us=x,push_us=p) for x,p in [(256000,490000),(256000,300000),(256001,490000),(None,490000)]]
assert [q['last_sample_before_push'] for q in r['join'](general,parsed)] == [True,False,None,None]
for replacement in [('256000 first', '25000 first'),('n=18', 'n=2'),('0/100/0','0/102/0'),('0/100/0','bad'),('peak_khz=300000','peak_khz=0')]:
    try: samp(line.replace(*replacement))
    except ValueError: pass
    else: raise AssertionError(replacement)
try: samp(line,line.replace('n=18','n=19'))
except ValueError: pass
else: raise AssertionError('conflicting duplicate')
print('PASS existing-boot absence, identical timestamps, mixed intervals, no near matches, cap change, colliding/truncated/invalid data')
