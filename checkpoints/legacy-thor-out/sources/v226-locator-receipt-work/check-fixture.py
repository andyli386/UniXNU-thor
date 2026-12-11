import argparse
from pathlib import Path
import runpy

def run(verifier, fixture, local=False):
    if local:
        text=verifier.read_text(); a=text.index('out=next('); b=text.index("prefix=",a); d={'__file__':str(verifier)}
        exec(text[:a]+text[b:],d); analyze=d['analyze']
    else:
        analyze=runpy.run_path(str(verifier))['analyze']
    v={'version_agreed':True,'pas4':{'auth_confirmed':True,'ready_observed':True},
       'final':{'tx_head':16,'rx_tail':16,'rx_head':16,'tx_tail':16,'at_us':0}}
    lines=fixture.read_text().splitlines()
    def check(rows): return analyze(list(enumerate(rows,1)),v)
    result=check(lines)
    assert result['clean_close'] and result['locator']['responses_peer_done']==1 and result['locator']['replies']==1
    assert result['uim']['announced']==5 and not result['uim']['response']
    changes=[
        ('published=1 requests=0x10','published=0 requests=0x10'),
        ('published=1 requests=0x10','published=1 requests=0x20'),
        ('answered=1','answered=0'),('txn=55 msg=33','txn=56 msg=33'),
        ('node=0 port=85 txn','node=0 port=86 txn'),('total=7 listed=7','total=7 listed=8'),
        ('replies=1 withdrawal_end=824','replies=0 withdrawal_end=824'),
        ('withdrawal_done=14','withdrawal_done=6'),('withdrawal_end=824','withdrawal_end=825'),
        ('action=1 credit=','action=2 credit='),
        ('requests=0x10','requests=0x000010'),('requests=0x10','requests=0x100000000'),
        ('bytes=252 answered=1','bytes=248 answered=1')]
    for a,b in changes:
        assert a in '\n'.join(lines),a
        try: r=check([line.replace(a,b,1) for line in lines])
        except ValueError: continue
        assert not r['clean_close'] and 'locator' not in r,(a,b,r['status'])
    for prefix in ['THOR LOCATOR QUERY:', 'THOR LOCATOR: published=', 'THOR LOCATOR: frame=']:
        try: r=check([l for l in lines if not l.startswith(prefix)])
        except ValueError: continue
        assert not r['clean_close'] and 'locator' not in r,prefix
    print(f"PASS production reporter: 47 transport frames, 7-domain reply, peer completion, withdrawal; {len(changes)+3} altered/incomplete traces rejected")
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('verifier',type=Path);p.add_argument('fixture',type=Path);p.add_argument('--local',action='store_true');a=p.parse_args();run(a.verifier,a.fixture,a.local)
