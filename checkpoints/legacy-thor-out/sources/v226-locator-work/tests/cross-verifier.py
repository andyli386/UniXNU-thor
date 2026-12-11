"""Independently parse complete records emitted by the production kernel reporter."""
from pathlib import Path
import runpy, subprocess, re, copy, difflib
p=Path(__file__).resolve().parents[1]
out=p/'build'
src=(p/'device/drivers/PongPower/ThorMssVersionKernel.inc').read_text()
method=src[src.index('    void reportChannel() const {'):src.index('    ThorMssVersion::Session session{};')]
decl='''#define EMIT_TRANSCRIPT 1
#define IOLog printf
struct Published {
    const Ch::Session *ownedChannel;
    Ch::Result channelResult;
    bool channelRequested;
'''+method+'};\n#undef IOLog\n'
base=(p/'tests/qrtr.cpp').read_text().replace('struct TestPort:',decl+'\nstruct TestPort:')
f=out/'published.cpp';f.write_text(base)
exe=out/'published'
subprocess.run(['xcrun','clang++','-std=c++17','-arch','arm64','-O1','-g','-fsanitize=address,undefined',
               '-I'+str(p/'device/drivers/PongPower'),'-iquote',str(p/'tests'),'-iquote',str(out),str(f),str(out/'smem.o'),'-o',str(exe)],check=True)
r=subprocess.check_output([exe],text=True)
decoder=runpy.run_path(str(p/'verify-channel-receipt.py'))['analyze']
version={'version_agreed':True,'pas4':{'auth_confirmed':True,'ready_observed':True},
         'final':{'tx_head':16,'rx_tail':16,'tx_tail':16,'rx_head':16,'at_us':2}}
def parse(lines):
    return decoder(list(enumerate(lines,3)),version)
for mode,n in [(0,8),(1,2),(2,0),(3,0),(4,0),(7,1),(8,1)]:
    body=r.split(f'START-DIR-{mode}\n')[1].split(f'END-DIR-{mode}\n')[0]
    (out/f'emitted-{mode}.txt').write_text(body)
    lines=body.splitlines()
    row=parse(lines)
    expected=dict(response=0 if mode==2 else 4,grants=n,announcements=n if mode<2 else 0)
    assert row['clean_close'] and row['post_qmi_directory']==expected
    assert row['sim_and_registration']=='untested'
    print(mode,row['qmi']['status'],row['post_qmi_directory'])
    if mode==0:
        ix=next(i for i,s in enumerate(lines) if s.startswith('THOR QRTR V223:'))
        for a,b in [('response=4','response=5'),('grants=8','grants=9'),('announcements=8','announcements=9')]:
            test=lines[:];test[ix]=test[ix].replace(a,b)
            try:parse(test)
            except ValueError:continue
            raise AssertionError(a)
        for test in [lines[:ix]+lines[ix+1:],lines[:ix]+[lines[ix]]+lines[ix:]]:
            try:parse(test)
            except ValueError:continue
            raise AssertionError('missing or duplicate directory')
        for a,b in [('intent=5 grant_tail=304','intent=5 grant_tail=296'),('source_intent=3','source_intent=2'),
                    ('result=1 error=57','result=0 error=57'),('intent=12 grant_tail=', 'intent=13 grant_tail=')]:
            test=body.replace(a,b);assert test!=body,a
            try:parsed=parse(test.splitlines())
            except ValueError:continue
            assert not parsed['clean_close'],a
print('PASS native kernel emitter x7, forged directory/source/transfer rejection')

for mode in range(6):
    body=r.split(f'START-PD-{mode}\n')[1].split(f'END-PD-{mode}\n')[0]
    (out/f'pd-receipt-{mode}.txt').write_text(body)
    row=parse(body.splitlines());q=row['qmi']
    assert row['clean_close'] and row['sim_and_registration']=='untested'
    assert q['service']=='servreg-query-state' and q['domain']=='msm/modem/root_pd'
    assert q['domain_state']==({0:'up',3:'down'}.get(mode))
    assert q['error']==(57 if mode==1 else 0)
    assert q['status']==('peer-completed' if mode>=4 else 'service-returned-error' if mode==1 else 'service-replied')
    if mode==0:
        for a,b in [('state_valid=1','state_valid=0'),('state=536870911','state=123'),('txn=2 msg=33','txn=1 msg=33'),
            ('chunk=60 left=0','chunk=44 left=0'),('service=66 instance=46081','service=66 instance=4610'),
            ('result=0 error=0','result=1 error=57'),('source_intent=2','source_intent=3')]:
            changed=body.replace(a,b);assert changed!=body,a
            try: row2=parse(changed.splitlines())
            except ValueError:continue
            assert not row2['clean_close'],a
    print('PDR',mode,q['status'],q['domain_state'])
print('PASS six real kernel-emitter/independent decoder PDR round trips and rejection paths')
for mode in range(7):
    body=r.split(f'START-UIM-{mode}\n')[1].split(f'END-UIM-{mode}\n')[0]
    result=parse(body.splitlines())
    assert result['clean_close'] and result['uim']['announced']==4
    assert result['uim']['status']==(mode==0) and result['uim']['present']==(mode==0)
    if mode==0:
        for a,b in [('announced=4','announced=3'),('present=1','present=2'),('port=37 tx_end','port=36 tx_end'),('chunk=40 left','chunk=44 left'),('response=5 result','response=4 result')]:
            forged=body.replace(a,b);assert forged!=body
            try:parse(forged.splitlines())
            except ValueError:continue
            raise AssertionError(a)
print('PASS v226 7 kernel report roundtrips + 5 rejected UIM forgeries')
