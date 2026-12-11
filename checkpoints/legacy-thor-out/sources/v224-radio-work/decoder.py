from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
f=Path('verify-channel-receipt.py')
base=(p.parent/'v223-unified'/f).read_text()
s=base
def e(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
e('    if [row[k] for k in (\'selected\',\'local_port\',\'txn\',\'msg\',\'queried\')]!=[1,16384,1,31,34]:', '''    pd='state_valid' in row
    if pd:
        if (row['local_port'],row['txn'],row['msg'])!=(16384,2,33):
            reject("unrecognized SERVREG request")
        valid=row['state_valid']
        if valid not in (0,1) or valid!=int(row['state'] in (0x0fffffff,0x1fffffff,0x2fffffff,0x7fffffff)):
            reject("invalid process domain state")
        if not valid and row['state']:
            reject("unexpected process domain state without validity")
        if valid and (not row['response_intent'] or row['result'] or row['body']<21 or row['tlvs']<2):
            reject("domain state without a successful response")
    elif [row[k] for k in ('selected','local_port','txn','msg','queried')]!=[1,16384,1,31,34]:''')
e("rx['command']==0x1f000102", "rx['command']==(0x21000202 if pd else 0x1f000102)")
e("        if line.startswith('THOR QMI V222: '):", """        if line.startswith('THOR QMI V224: '):
            if query is not None or probe is None or reply is None or followup is None or end:
                raise ValueError("out-of-order SERVREG QMI summary")
            query=parse(line.removeprefix('THOR QMI V224: '),
                        'source_intent peer_node peer_port local_port txn msg tx_end send_tail done response_intent body tlvs result error state_valid state'.split())
            query_at=at
            continue
        if line.startswith('THOR QMI V222: '):""")
e("                if (sent or closeend or id!=1 or f['chunk']!=44 or reply['credit_size']<44 or\n                    not src or not src['valid_server'] or src['service']!=43 or src['instance']&255!=2 or", """                pd='state_valid' in query
                size=60 if pd else 44
                if (sent or closeend or id!=1 or f['chunk']!=size or reply['credit_size']<size or
                    not src or not src['valid_server'] or
                    (pd and (src['service'],src['instance'])!=(66,0xb401)) or
                    (not pd and (src['service']!=43 or src['instance']&255!=2)) or""")
e('                tx+=64\n                sent=tx','                tx+=16+((size+7)&~7)\n                sent=tx')
e("                detail['qmi']=dict(query,status=query_status)","""                detail['qmi']=dict(query,status=query_status)
                if 'state_valid' in query:
                    detail['qmi']['service']='servreg-query-state'
                    detail['qmi']['domain']='msm/modem/root_pd'
                    detail['qmi']['domain_state']={0x0fffffff:'down',0x1fffffff:'up',0x2fffffff:'early-down',0x7fffffff:'uninitialized'}.get(query['state'])""")
(p/f).write_text(s)
(p/'0002-process-domain-receipt.patch').write_text(''.join(difflib.unified_diff(base.splitlines(True),s.splitlines(True),'a/'+str(f),'b/'+str(f))))
