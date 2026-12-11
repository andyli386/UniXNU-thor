from pathlib import Path
root=Path(__file__).resolve().parent
src=(root.parent/'v221-unified/verify-channel-receipt.py').read_text()
def replace(old,new):
 global src
 assert src.count(old)==1,old
 src=src.replace(old,new)

replace("def __init__(self, intent=2):","def __init__(self, intent=2, capacity=64):\n        self.capacity = capacity")
replace("not 0<value<=64 or not is_event","not 0<value<=self.capacity or not is_event")
replace('def analyze(lines,version):','''def check_qmi(row, sent, completed, followups, tail):
    def reject(message):
        raise ValueError("SSCTL query: "+message)
    if [row[k] for k in ('selected','local_port','txn','msg','queried')]!=[1,16384,1,31,34]:
        reject("unrecognized service request")
    if row['tx_end']!=sent or row['done']!=completed:
        reject("summary contradicts transmit events")
    if not sent:
        if any(row[k] for k in ('source_intent','peer_node','peer_port','send_tail','response_intent',
                                 'body','tlvs','result','error')):
            reject("reported a route or reply without transmission")
        return "not-sent"
    if completed and tail<sent:
        reject("peer completion precedes request consumption")
    intent=row['response_intent']
    if not intent:
        if any(row[k] for k in ('body','tlvs','result','error')):
            reject("reported QMI fields without a response")
        return "peer-completed" if completed else "sent-unconfirmed"
    rx=followups.get(intent)
    if not rx or not row['source_intent']<intent<=5:
        reject("response received outside its query")
    length=row['body']
    if not (14<=length<=128 and rx['complete'] and tail>=sent and rx['bytes']==32+((length+3)//4)*4 and
            rx['type']==1 and rx['version']==1 and rx['length']==length and not rx['confirm'] and
            (rx['src_node'],rx['src_port'])==(row['peer_node'],row['peer_port']) and
            (rx['dst_node'],rx['dst_port'])==(1,16384) and rx['command']==0x1f000102 and not rx['control']):
        reject("invalid response endpoint, header, or extent")
    if (row['tlvs']==1 and length!=14) or not 1<=row['tlvs']<=1+(length-14)//3 or not (
        (row['result']==0 and row['error']==0) or (row['result']==1 and 0<row['error']<=65535)):
        reject("invalid result TLV")
    return "service-replied" if row['result']==0 else "service-returned-error"


def analyze(lines,version):''')
replace('    max_frames=46','''    max_frames=46
    query=None
    query_at=None
    sent=completed=0
    query_status=None''')
replace("        if line.startswith('THOR QRTR V221: '):",'''        if line.startswith('THOR QMI V222: '):
            if query is not None or probe is None or reply is None or followup is None or end:
                raise ValueError("out-of-order SSCTL QMI summary")
            query=parse(line.removeprefix('THOR QMI V222: '),
                        'selected source_intent peer_node peer_port local_port txn msg queried tx_end send_tail done response_intent body tlvs result error'.split())
            query_at=at
            continue
        if line.startswith('THOR IPCRTR V222: '):
            if end or head or intent_head or request_head or probe or reply:
                raise ValueError("late SSCTL QMI event")
            row=parse(line.removeprefix('THOR IPCRTR V222: '),frame_keys+['value','chunk','left'])
            frames.append(dict(at_us=at,qmi=True,**row))
            max_frames=72
            if len(frames)>max_frames:raise ValueError("oversized QMI trace")
            continue
        if line.startswith('THOR QRTR V221: '):
            if query is not None:raise ValueError("extended summary after QMI summary")''')
replace('            max_frames=70','            max_frames=max(max_frames,70)')
replace("            detail['one_rx']=probe","            detail['one_rx']=probe\n            if query is not None:\n                detail['qmi']=dict(query,status=query_status)")
replace("        if f.get('followup'):",'''        if f.get('qmi'):
            if not query or not reply or not probe or not ack or not ackend or rc or reply_done!=14:
                raise ValueError("QMI lacks a live acknowledged channel and reusable HELLO credit")
            if f['value']!=reply['credit_id'] or f['left']:
                raise ValueError("QMI used an unproven peer intent")
            if (f['op'],cmd)==('tx',9):
                src=followup if active_intent==2 else extra.get(active_intent)
                if (sent or closeend or id!=1 or f['chunk']!=44 or reply['credit_size']<44 or
                    not src or not src['valid_server'] or src['service']!=43 or src['instance']&255!=2 or
                    (src['node'],src['port'])!=(query['peer_node'],query['peer_port']) or
                    not transfers[active_intent].done or query['source_intent']!=active_intent or active_intent>4 or
                    query['send_tail']!=tx or query['send_tail']<transfers[active_intent].done_end):
                    raise ValueError("QMI route, previous RX_DONE or request credit not proven")
                tx+=64
                sent=tx
            elif f['op']=='rx' and cmd in (6,14):
                if not sent or completed or id!=remote or f['chunk']:
                    raise ValueError("QMI completion without matching live request")
                completed=cmd
                rx+=8
            else:raise ValueError("unsupported QMI transport event")
        elif f.get('followup'):''')
replace("                transfers[intent]=FollowupRx(intent)","                capacity=160 if sent and query and (not query['response_intent'] or intent<=query['response_intent']) else 64\n                transfers[intent]=FollowupRx(intent,capacity)")
replace("    if ack and tail<openend",'''    if query is not None:
        if previous_time is None or not previous_time<=query_at<=end['at_us']:
            raise ValueError("QMI summary time outside event sequence")
        query_status=check_qmi(query,sent,completed,extra,tail)
    if ack and tail<openend''')
replace("tail_before_request=f.get('grant_tail',0)","tail_before_request=f.get('grant_tail',0)\n                if sent and tail_before_request!=tx:raise ValueError('new grant before query drain')")
(root/'verify-channel-receipt.py').write_text(src)
