from pathlib import Path
import runpy
test=Path(__file__).resolve().parent
o=test.parents[1]
p=runpy.run_path(str(test/'receipt.py'))
verify=p['verify']
old=runpy.run_path(str(o/'v224-wifi-work/tests/receipt.py'))['verify']
log=next(o.glob('recovery-v224-history-*/v224-*/timeline.tsv'))
rows=[(int(t),s) for t,s in (l.split('\t',1) for l in log.read_text().splitlines() if '\t' in l)]
stock=next(t for t,s in rows if 'THOR WLAN V221: slot=a firmware=stock-match ' in s)
assert verify(rows,stock)==old(rows,stock)
base=[(t,s) for t,s in rows if s.startswith(('THOR WLAN V223:','THOR WLAN V224:'))]
t=base[-1][0]+1
line='THOR WLAN V225: pipe=external-selected before=0x102 active=0x100 after=0x102 vote=0x27 branch=0x80000000 end_vote=0x27 end_branch=0x80000000 attempted=1 restored=1'
fab='THOR WLAN V225: noc_votes=0x1000 noc_branch=0x220 rate_cmd=0x80000000 rate_cfg=0x10b rate_branch=0x80000000'
def get(pipe=line,parents=base,rest=fab):return verify(parents+[(t,pipe),(t+1,rest)],stock)['pipe_parent']
assert get()['state']=='external-selected'
assert get(line.replace('external-selected','select-unconfirmed').replace('active=0x100','active=0x102'))['restored']
def reject(*args):
    try:get(*args)
    except ValueError:return
    raise AssertionError(args)
for a,b in [('active=0x100','active=0x102'),('before=0x102','before=0x100'),('vote=0x27','vote=0x37'),('branch=0x80000000','branch=0x0'),('after=0x102','after=0'),('restored=1','restored=0')]:
    reject(line.replace(a,b))
r=[(time,s.replace('bus=bus-clocked','bus=child-restore-failed').replace('ref_restored=1','ref_restored=0').replace('bus_restored=1','bus_restored=0')) for time,s in base]
ret=line.replace('external-selected','restore-unconfirmed').replace('after=0x102','after=0x100').replace('restored=1','restored=0')
assert not get(ret,r)['restored']
assert not get(ret.replace('restore-unconfirmed','gate-changed').replace('end_vote=0x27','end_vote=0x37'),r)['restored']
reject(ret)
reject(line,base,fab+'x')
u='0xffffffff'
for state,src,vote,br in [('external-inherited','0','0x27','0x80000000'),('pipe-busy-or-unknown','0x2','0x37','0x80000000'),('source-unknown','0x3','0x27','0x80000000')]:
    msg=f'THOR WLAN V225: pipe={state} before={src} active={u} after={u} vote={vote} branch={br} end_vote={u} end_branch={u} attempted=0 restored=0'
    assert not get(msg)['attempted']
print('PASS real v224 replay; selected, refused, retained, inherited, busy or unknown PIPE source; negative source, cbcr, ordering and ownership validation')
