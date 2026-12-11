from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
base=(p.parent/'v225-unified/verify-channel-receipt.py').read_text()
s=base
def e(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
e('    query_status=None','    uim=None\n    u_sent=u_done=0\n    query_status=None')
e("        if line.startswith('THOR QRTR V223: '):",'''        if line.startswith('THOR UIM V226: '):
            if uim is not None or directory is None or end or 'state_valid' not in query:
                raise ValueError("unexpected UIM receipt")
            uim=parse(line.removeprefix('THOR UIM V226: '),
                      'directory_ms announced node port tx_end done response result error status slots present absent fault'.split())
            continue
        if line.startswith('THOR QRTR V223: '):''')
s=s.replace('intent>13:', 'intent>14:').replace("row['intent']<=13:", "row['intent']<=14:").replace('136 if row', '146 if row').replace('else 70)','else 74)')
e("            if (f['op'],cmd)==('tx',9):\n                src=", '''            if f['op']=='tx' and cmd==9 and sent:
                announced=uim['announced'] if uim else 0
                origin=followup if announced==2 else extra.get(announced)
                if (not uim or u_sent or completed!=14 or query['state']!=0x1fffffff or
                    not query['response_intent'] or active_intent<query['response_intent'] or
                    announced>active_intent or not origin or not origin['valid_server'] or
                    origin['service']!=11 or origin['instance']&255!=1 or
                    (origin['node'],origin['port'])!=(uim['node'],uim['port']) or
                    not transfers[active_intent].done or closeend or id!=1 or f['chunk']!=40):
                    raise ValueError("unproven UIM request")
                tx+=56
                u_sent=tx
            elif f['op']=='rx' and cmd in (6,14) and u_sent:
                if u_done or id!=remote or f['chunk']:
                    raise ValueError("unproven UIM TX completion")
                u_done=cmd
                rx+=8
            elif (f['op'],cmd)==('tx',9):
                src=''')
e('intent>response+8)', 'intent>response+8+int(uim is not None))')
e('via_response=after_reply and active_intent==response','via_response=after_reply and (active_intent==response or (u_sent and active_intent==uim["response"]))')
e('                transfers[intent]=FollowupRx(intent,capacity)','''                if u_sent and (not uim['response'] or intent<=uim['response']):capacity=504
                transfers[intent]=FollowupRx(intent,capacity)''')
e('len(after)>8 or','len(after)>8+int(uim is not None) or')
e("            if reply is not None:\n                detail['hello_reply']",'''            if uim is not None:detail['uim']=uim
            if reply is not None:
                detail['hello_reply']''')
e("    if ack and tail<openend",'''    if uim is not None:
        u=uim
        origin=followup if u['announced']==2 else extra.get(u['announced'])
        if u['announced']:
            if (not origin or not origin['valid_server'] or origin['service']!=11 or origin['instance']&255!=1 or
                (origin['node'],origin['port'])!=(u['node'],u['port'])):raise ValueError("unproven UIM server")
        elif u['node'] or u['port']:raise ValueError("unadvertised UIM address")
        if (u['tx_end'],u['done'])!=(u_sent,u_done):raise ValueError("UIM transport summary mismatch")
        if u['directory_ms'] and (not query['state_valid'] or query['state']!=0x1fffffff):
            raise ValueError("extended window without an UP relay")
        if u['response']:
            r=extra.get(u['response'])
            if (not u_sent or not r or not r['complete'] or tail<u_sent or r['type']!=1 or r['version']!=1 or
                not 14<=r['length']<=472 or r['bytes']!=32+((r['length']+3)&~3) or r['confirm'] or
                r['command']!=0x2f000302 or (r['src_node'],r['src_port'])!=(u['node'],u['port']) or
                (r['dst_node'],r['dst_port'])!=(reply['local'],16385) or
                u['result'] not in (0,1) or (u['result']==0)!=(u['error']==0) or
                u['error']>65535 or u['result'] and u['status']):raise ValueError("unproven UIM reply")
        elif any(u[k] for k in ('result','error','status')):raise ValueError("UIM result without a reply")
        if (u['status'] not in (0,1) or u['slots']!=u['present']+u['absent']+u['fault'] or
            u['slots']>255 or u['slots'] and not u['status']):raise ValueError("unproven SIM status")
    if ack and tail<openend''')
(p/'verify-channel-receipt.py').write_text(s)
(p/'0002-verify-uim-receipt.patch').write_text(''.join(difflib.unified_diff(base.splitlines(True),s.splitlines(True),'a/verify-channel-receipt.py','b/verify-channel-receipt.py')))
