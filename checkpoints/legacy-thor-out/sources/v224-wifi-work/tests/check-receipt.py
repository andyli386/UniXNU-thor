from pathlib import Path
import runpy
p=Path(__file__).resolve().parent
verify=runpy.run_path(str(p/'receipt.py'))['verify']
old=runpy.run_path(str(p.parents[1]/'v223-wifi-work/tests/receipt.py'))['verify']
trace=next(p.parents[1].glob('recovery-v223-history-*/v223-A285DA8B-*/timeline.tsv'))
rows=[(int(a),b) for a,b in (line.split('\t',1) for line in trace.read_text().splitlines() if '\t' in line)]
stock=next(t for t,s in rows if 'THOR WLAN V221: slot=a firmware=stock-match ' in s)
r=verify(rows,stock);assert r==old(rows,stock) and r['state']=='ref-clocked'
ref=next(s for t,s in rows if s.startswith('THOR WLAN V223: '))
ok='THOR WLAN V224: aux=aux-clocked mx=8/4 cx=9/4 cfg=0 initial_vote=0x4002c3e7 active_vote=0x4002c3ef root=0 cbcr=0x220 final_vote=0x4002c3e7 owned=1 restored=1'
def check(aux,up=ref):return verify([(2,up),(3,aux)],1)['aux_clock']
assert check(ok)['rate_hz']==19200000
assert check(ok.replace('0x4002c3e7','0x4002c3ef').replace('owned=1','owned=0'))['restored']
ret=ref.replace('bus=bus-clocked','bus=child-restore-failed').replace('after=0x80000000','after=0x1').replace('ref_restored=1','ref_restored=0').replace('bus_restored=1','bus_restored=0')
failed=ok.replace('final_vote=0x4002c3e7','final_vote=0x4002c3ef').replace('restored=1','restored=0')
assert not check(failed,ret)['restored']
assert not check(failed,ret.replace('before=0x80000000','before=0x1').replace('owned=1','owned=0'))['restored']
def bad(aux,up=ref):
    try:check(aux,up)
    except ValueError:return
    raise AssertionError(aux)
for a,b in [('root=0 ','root=0x80000000 '),('mx=8/4','mx=1/4'),('cfg=0 ','cfg=0x500 '),
            ('cbcr=0x220','cbcr=0x80000220'),('active_vote=0x4002c3ef','active_vote=0x4002c3e7'),
            ('owned=1','owned=0'),('final_vote=0x4002c3e7','final_vote=0x4002c3ef')]:
    bad(ok.replace(a,b))
bad(failed);bad(ok,ref.replace('ref-clocked','ref-timeout'))
print('PASS v223 hardware replay, full/inherited AUX, both retained-parent paths, wrong route/rate/gate/voltage/ownership/restoration')
