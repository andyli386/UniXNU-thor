from pathlib import Path
import runpy
tests=Path(__file__).resolve().parent
out=tests.parents[1]
verify=runpy.run_path(str(tests/'receipt.py'))['verify']
old=runpy.run_path(str(out/'v225-wifi-work/tests/receipt.py'))['verify']
log=next(out.glob('recovery-v225-history-*/v225-*/timeline.tsv'))
rows=[(int(t),s) for t,s in (l.split('\t',1) for l in log.read_text().splitlines() if '\t' in l)]
stock=next(t for t,s in rows if 'THOR WLAN V221: slot=a firmware=stock-match ' in s)
assert old(rows,stock)==verify(rows,stock)
rows=[(t,s) for t,s in rows if s.startswith(('THOR WLAN V223:','THOR WLAN V224:','THOR WLAN V225:'))]
message='THOR WLAN V226: fabric=fabric-voted before=0xe1a57f active=0xe9bd7f after=0xe1a57f owned=0x81800 aggre0=0x80000000 aggre1=0 tbu=0 restored=1'
def check(msg,rows=rows):return verify(rows+[(rows[-1][0]+1,msg)],stock)['fabric']
assert check(message)['state']=='fabric-voted'
def reject(msg):
    try:check(msg)
    except ValueError:return
    raise AssertionError(msg)
for src,dst in [('active=0xe9bd7f','active=0xe1a57f'),('owned=0x81800','owned=0'),('after=0xe1a57f','after=0xe9bd7f'),('restored=1','restored=0')]:
    reject(message.replace(src,dst))
ret=message.replace('fabric-voted','restore-unconfirmed').replace('after=0xe1a57f','after=0xe9bd7f').replace('restored=1','restored=0')
reject(ret)
kept=[(t,s.replace('bus=bus-clocked','bus=child-restore-failed').replace('bus_restored=1','bus_restored=0').replace('ref_restored=1','ref_restored=0')) for t,s in rows]
assert not check(ret,kept)['restored']
print('PASS v225 real-log compatibility; v226 full vote and parent receipts; missing vote, ownership, false restore and lost parents rejected')
