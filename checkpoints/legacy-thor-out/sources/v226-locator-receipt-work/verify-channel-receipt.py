"""Validate IPCRTR control events against the same boot's VERSION and PAS4 evidence."""
import argparse
import json
from pathlib import Path
import re
import runpy
from uuid import UUID

root=Path(__file__).resolve().parent
out=next(p for p in root.parents if (p/'v209-cellular-version/verify-receipt.py').is_file())
v209=runpy.run_path(str(out/'v209-cellular-version/verify-receipt.py'))
prefix='THOR IPCRTR V212: '
frame_keys='frame op cmd cid tx_head rx_tail'.split()
final_keys='final established rcid local_ack remote_close close_ack blocked_cmd tx_head tx_tail rx_tail rx_head'.split()
outcomes={'closed','peer-closed-early','blocked','invalid','epoch','version-unconfirmed','timeout'}
def parse(s,keys):
    fields={}
    for part in s.split():
        k,sep,v=part.partition('=')
        if not sep or k not in keys or k in fields:raise ValueError('unknown or duplicate receipt field')
        if k not in ('op','final','name'):
            if not re.fullmatch(r'0|[1-9][0-9]{0,9}',v) or int(v)>0xffffffff:raise ValueError('invalid counter')
            v=int(v)
        fields[k]=v
    if fields.keys()!=set(keys):raise ValueError('missing receipt fields')
    return fields

"""Reads after the AP HELLO require a fresh, peer-requested local intent."""
class FollowupRx:
    def __init__(self, intent=2, capacity=64):
        self.capacity = capacity
        self.intent = intent
        self.done_end = 0
        self.request = self.credit = self.grant = 0
        self.used = self.fragments = self.remaining = 0
        self.done = False

    def step(self, frame, previous, after, tx_head, peer, acknowledged, peer_closed, local_closing):
        op, cmd, cid = (frame[k] for k in ('op','cmd','cid'))
        value, count, left = (frame[k] for k in ('value','chunk','left'))
        change = (op, cmd)
        if not acknowledged or peer_closed or (local_closing and cmd not in (9,12,6)) or cid != (1 if op=='tx' else peer):
            raise ValueError('follow-up transfer outside acknowledged, live peer channel')
        if change not in {('rx',7),('tx',5),('tx',8),('rx',9),('rx',12),('tx',6)}:
            raise ValueError('invalid follow-up transfer')
        if cmd not in (9,12) and (count or left):
            raise ValueError('unexpected control payload')
        def is_event(other, direction, code):
            return other.get('followup') and other.get('intent', 2)==self.intent and (other.get('op'),other.get('cmd'))==(direction,code)
        if change==('rx',7):
            if self.request or not 0<value<=self.capacity or not is_event(after,'tx',5):
                raise ValueError('follow-up credit request inconsistent with grant')
            self.request=value
            return 0,8
        if change==('tx',5):
            if not is_event(previous,'rx',7) or self.credit or not self.request or value!=self.request:
                raise ValueError('follow-up intent advertisement contradicts peer size')
            self.credit=value
            return 16,0
        if change==('tx',8):
            if not is_event(previous,'tx',5) or not self.credit or self.grant or value!=1:
                raise ValueError('follow-up intent lacks matching grant acknowledgement')
            self.grant=tx_head+8
            return 8,0
        if change==('tx',6):
            if (value!=self.intent or self.done or not self.used or self.remaining or 
                not (is_event(previous,'rx',9) or is_event(previous,'rx',12))):
                raise ValueError('follow-up RX_DONE is not for last fragment of local intent')
            self.done=True
            self.done_end=tx_head+8
            return 8,0
        if (not self.grant or self.done or value!=self.intent or not 0<count<=self.credit-self.used or
            left>self.credit-self.used-count or self.fragments>=4 or (left and self.fragments==3) or
            (cmd!=9 if not self.fragments else cmd!=12 or count+left!=self.remaining) or
            (not left and not is_event(after,'tx',6))):
            raise ValueError('invalid follow-up QRTR fragment')
        self.used+=count
        self.fragments+=1
        self.remaining=left
        return 0,16+((count+7)//8)*8

    def check_summary(self, receipt, first_route, local, tx_tail):
        if ((receipt['credit'],receipt['grant_end'],receipt['fragments'],receipt['bytes'],receipt['complete'])
            !=(self.credit,self.grant,self.fragments,self.used,int(self.done)) or self.used and tx_tail<self.grant):
            raise ValueError('follow-up summary contradicts transport')
        fields=('version','type','length','src_node','src_port','dst_node','dst_port','confirm')
        if self.used<32 and any(receipt[k] for k in fields) or self.used<36 and receipt['command']:
            raise ValueError('unread follow-up header exposed')
        control = (receipt['type'] if self.done and self.used==52 and receipt['version']==1 and receipt['length']==20
                   and receipt['dst_port'] in (0xffff,0xfffffffe) and receipt['type']==receipt['command']
                   and 2<=receipt['type']<=11 else 0)
        if receipt['control']!=control:
            raise ValueError('unproven follow-up QRTR classification')
        if control!=4 and any(receipt[k] for k in ('service','instance','node','port')):
            raise ValueError('unproven follow-up service payload')
        valid = (control==4 and first_route and first_route['type']==2
                 and receipt['src_node']==receipt['node']==first_route['src_node']
                 and receipt['src_port']==receipt['dst_port']==0xfffffffe
                 and receipt['dst_node'] in (local,0xffffffff) and receipt['confirm']==0 
                 and receipt['service']!=0 and 0<receipt['port']<0xfffffffe)
        if receipt['valid_server']!=int(bool(valid)):
            raise ValueError('unproven peer service announcement')


def check_qmi(row, sent, completed, followups, tail):
    def reject(message):
        raise ValueError("SSCTL query: "+message)
    pd='state_valid' in row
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
    elif [row[k] for k in ('selected','local_port','txn','msg','queried')]!=[1,16384,1,31,34]:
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
            (rx['dst_node'],rx['dst_port'])==(1,16384) and rx['command']==(0x21000202 if pd else 0x1f000102) and not rx['control']):
        reject("invalid response endpoint, header, or extent")
    if (row['tlvs']==1 and length!=14) or not 1<=row['tlvs']<=1+(length-14)//3 or not (
        (row['result']==0 and row['error']==0) or (row['result']==1 and 0<row['error']<=65535)):
        reject("invalid result TLV")
    return "service-replied" if row['result']==0 else "service-returned-error"


class LocatorReceipt:
    """Replay the AP locator's independent credit stream on the open IPCRTR channel."""
    def __init__(self):
        self.summary = None
        self.report_times = []
        self.queries = {}
        self.received = []
        self.answered = []
        self.sent = {}
        self.completed = {}
        self.used_credits = set()
        self.retired = set()
        self.acknowledged_responses = 0
        self.consumed = 0

    def read_summary(self, text):
        # The kernel uses %#x for the request mask; zero is rendered as 0.
        match = re.fullmatch(r'published=([01]) requests=(0|0x[1-9a-f][0-9a-f]{0,7}) replies=(\d+) withdrawal_end=(\d+) withdrawal_done=(\d+)', text)
        if not match or self.summary is not None:
            raise ValueError('invalid or duplicate locator summary')
        published, mask, replies, end, done = match.groups()
        self.summary = dict(published=int(published), requests=int(mask,0), replies=int(replies),
                            withdrawal_end=int(end), withdrawal_done=int(done))

    def read_query(self, text):
        q = parse(text,'intent node port txn msg total listed error bytes answered'.split())
        i = q['intent']
        if i in self.queries or not 3<=i<=18 or len(self.queries)>=4 or q['answered']>1:
            raise ValueError('invalid or duplicate locator query')
        self.queries[i] = q

    def receive(self, intent, row, route, local):
        q = self.queries.get(intent)
        if not q:
            return
        if (1 not in self.sent or 3 in self.sent or not row['complete'] or
            row['version']!=1 or row['type']!=1 or row['control'] or row['confirm'] or
            not 7<=row['length']<=96 or row['bytes']!=32+((row['length']+3)&~3) or
            (row['src_node'],row['src_port'])!=(q['node'],q['port']) or q['node']!=route['src_node'] or
            not 0<q['port']<0xfffffffe or (row['dst_node'],row['dst_port'])!=(local,0x4002) or
            q['txn']>65535 or q['msg']>65535 or
            row['command']!=((q['txn']<<8)|((q['msg']&255)<<24))):
            raise ValueError('unproven locator QMI request')
        # GET_DOMAIN_LIST is the only supported query. Unknown messages receive
        # NOT_SUPPORTED, malformed TLVs receive MALFORMED_MSG.
        total, listed, err, n = (q[k] for k in ('total','listed','error','bytes'))
        if ((q['msg']!=33 and err!=94) or (q['msg']==33 and err not in (0,1)) or
            total not in (0,1,7) or listed>total or err and (total or listed or n!=48) or
            not 48<=n<=252 or n%4 or (not err and not total and n!=56)):
            raise ValueError('contradictory locator QMI reply metadata')
        if not err:
            domains = ('msm/modem/root_pd','msm/adsp/root_pd','msm/adsp/audio_pd','msm/adsp/charger_pd',
                       'msm/cdsp/root_pd','msm/slpi/root_pd','msm/slpi/sensor_pd')
            sets = [domains] if total==7 else [(domains[0],),(domains[2],)] if total==1 else [()]
            expected = set()
            for providers in sets:
                page = providers[len(providers)-listed:]
                payload = 24 + (4 if providers else 0) + sum(10+len(name) for name in page)
                expected.add(32+((payload+3)&~3))
            if n not in expected: raise ValueError('locator response length contradicts directory page')
        self.received.append(intent)

    def step(self, f, tx, peer, closed, closing, hello, retired, query, transfers, qmi_done):
        action, credit, count = (f[k] for k in ('action','credit','bytes'))
        if (not self.summary or not hello or qmi_done!=14 or not query or not query.get('state_valid') or
            query['state']!=0x1fffffff or not query['response_intent'] or
            not transfers.get(query['response_intent']) or not transfers[query['response_intent']].done or
            credit==hello['credit_id'] or action not in (1,2,3)):
            raise ValueError('locator outside confirmed modem root-PD session')
        if f['op']=='tx':
            if closed or closing or f['cmd']!=9 or f['cid']!=1 or credit in self.retired or 3 in self.sent:
                raise ValueError('invalid locator TX transfer')
            if action==1:
                if self.sent or count!=52 or retired<3: raise ValueError('invalid locator publication')
            elif action==2:
                k = len(self.answered)
                if (1 not in self.completed or 2 in self.sent and 2 not in self.completed or
                    k>=len(self.received) or count!=self.queries[self.received[k]]['bytes']):
                    raise ValueError('locator response without completed query/available slot')
                self.answered.append(self.received[k])
            elif 1 not in self.sent or count!=52 or credit in self.used_credits:
                raise ValueError('locator withdrawal used an unreserved or already spent credit')
            self.used_credits.add(credit)
            if len(self.used_credits)+1>retired: raise ValueError('locator used more credit IDs than advertised')
            step = 16 + ((count+7)&~7)
            self.sent[action] = (credit,tx+step)
            self.completed.pop(action,None)
            return step,0
        if (f['op']!='rx' or f['cid']!=peer or f['cmd'] not in (6,14) or count or
            action not in self.sent or action in self.completed or credit!=self.sent[action][0]):
            raise ValueError('locator RX_DONE does not match outstanding credit and action')
        self.completed[action]=f['cmd']
        self.consumed=max(self.consumed,self.sent[action][1])
        if f['cmd']==6: self.retired.add(credit)
        if action==2: self.acknowledged_responses+=1
        return 0,8

    def check(self, tail, first, last):
        if not self.summary:
            if self.queries or self.sent: raise ValueError('locator missing terminal summary')
            return
        if self.report_times!=sorted(self.report_times) or not first<=self.report_times[0]<=self.report_times[-1]<=last:
            raise ValueError('out-of-order locator reports')
        s=self.summary
        if (s['published']!=int(1 in self.sent) or set(self.queries)!=set(self.received) or
            s['requests']!=sum(1<<i for i in self.received) or
            self.answered!=[i for i in self.received if self.queries[i]['answered']] or
            s['replies']!=len(self.answered) or s['withdrawal_end']!=self.sent.get(3,(0,0))[1] or
            s['withdrawal_done']!=self.completed.get(3,0) or tail<self.consumed):
            raise ValueError('locator summary contradicts transport')

    def report(self):
        return dict(**self.summary,publication_peer_done=self.completed.get(1,0),
                    responses_peer_done=self.acknowledged_responses,queries=list(self.queries.values()))


def analyze(lines,version):
    frames=[];end=None;head=None;intent_head=None;request_head=None
    route=None
    reply=None
    reply_at=None
    probe=None
    validated_probe=False
    followup=None
    follow_at=None
    follow_keys='credit grant_end fragments bytes complete version type length src_node src_port dst_node dst_port confirm command control service instance node port valid_server'.split()
    next_rx=FollowupRx()
    transfers={2:next_rx}
    extra={}
    extra_times={}
    max_frames=46
    query=None
    query_at=None
    sent=completed=0
    uim=None
    u_sent=u_done=0
    query_status=None
    directory=None
    directory_at=None
    loc=LocatorReceipt()
    for at,line in lines:
        if probe and line.startswith('THOR IPCRTR V') and ': frame=' in line:
            raise ValueError('frame after printed RX summary')
        if line.startswith('THOR LOCATOR QUERY: '):
            if uim is None or loc.summary or end or head or intent_head or request_head:
                raise ValueError('out-of-order locator query')
            loc.report_times.append(at)
            loc.read_query(line.removeprefix('THOR LOCATOR QUERY: '))
            continue
        if line.startswith('THOR LOCATOR: '):
            row=line.removeprefix('THOR LOCATOR: ')
            if row.startswith('frame='):
                if end or head or intent_head or request_head or probe or reply:
                    raise ValueError('late locator transport')
                frames.append(dict(at_us=at,locator=True,**parse(row,frame_keys+['action','credit','bytes'])))
                max_frames=190
                if len(frames)>max_frames: raise ValueError('oversized locator trace')
            else:
                if uim is None or end or head or intent_head or request_head:
                    raise ValueError('out-of-order locator summary')
                loc.read_summary(row)
                loc.report_times.append(at)
            continue
        if line.startswith('THOR UIM V226: '):
            if uim is not None or directory is None or end or 'state_valid' not in query:
                raise ValueError("unexpected UIM receipt")
            uim=parse(line.removeprefix('THOR UIM V226: '),
                      'directory_ms announced node port tx_end done response result error status slots present absent fault'.split())
            continue
        if line.startswith('THOR QRTR V223: '):
            if directory is not None or query is None or end or head or intent_head or request_head:
                raise ValueError("out-of-order post-QMI directory receipt")
            directory=parse(line.removeprefix('THOR QRTR V223: '),'response grants announcements'.split())
            directory_at=at
            continue
        if line.startswith('THOR QMI V224: '):
            if query is not None or probe is None or reply is None or followup is None or end:
                raise ValueError("out-of-order SERVREG QMI summary")
            query=parse(line.removeprefix('THOR QMI V224: '),
                        'source_intent peer_node peer_port local_port txn msg tx_end send_tail done response_intent body tlvs result error state_valid state'.split())
            query_at=at
            continue
        if line.startswith('THOR QMI V222: '):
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
            max_frames=max(max_frames,72)
            if len(frames)>max_frames:raise ValueError("oversized QMI trace")
            continue
        if line.startswith('THOR QRTR V221: '):
            if query is not None:raise ValueError("extended summary after QMI summary")
            if followup is None or end or head or intent_head or request_head:
                raise ValueError('extra announcement outside HELLO and first follow-up')
            row=parse(line.removeprefix('THOR QRTR V221: '), follow_keys+['intent'])
            intent=row['intent']
            if intent!=3+len(extra) or intent>18:
                raise ValueError('out-of-order extra announcement')
            extra[intent]=row
            extra_times[intent]=at
            continue
        if line.startswith('THOR IPCRTR V221: '):
            if end or head or intent_head or request_head or probe or reply:
                raise ValueError('late extra transport frame')
            row=parse(line.removeprefix('THOR IPCRTR V221: '),frame_keys+['value','chunk','left','intent','grant_tail'])
            if not 3<=row['intent']<=18:
                raise ValueError('invalid extra intent')
            max_frames=max(max_frames,146 if row['intent']>5 else 74)
            frames.append(dict(at_us=at,followup=True,**row))
            if len(frames)>max_frames:raise ValueError('oversized trace')
            continue
        if line.startswith('THOR QRTR V219: '):
            if followup is not None or reply is None or probe is None or end or head or intent_head or request_head:
                raise ValueError('follow-up summary outside completed HELLO evidence')
            followup=parse(line.removeprefix('THOR QRTR V219: '),
                    follow_keys)
            follow_at=at
            continue
        if line.startswith('THOR IPCRTR V219: '):
            if end or head or intent_head or request_head or probe or reply:
                raise ValueError('late follow-up record')
            frames.append(dict(at_us=at,followup=True,**parse(line.removeprefix('THOR IPCRTR V219: '),frame_keys+['value','chunk','left'])))
            continue
        if line.startswith('THOR QRTR V218: '):
            if reply is not None or probe is None or end or head or intent_head or request_head:
                raise ValueError('missing or late HELLO reply summary')
            reply=parse(line.removeprefix('THOR QRTR V218: '),
                        'local credit_frame credit_id credit_size tx_end done'.split())
            reply_at=at
            continue
        if line.startswith('THOR IPCRTR V218: '):
            if end or head or intent_head or request_head or probe or reply:
                raise ValueError('late HELLO reply event')
            f=dict(at_us=at,**parse(line.removeprefix('THOR IPCRTR V218: '),frame_keys+['value','chunk','left']))
            if (f['op'],f['cmd']) not in {('tx',9),('rx',6),('rx',14)}:
                raise ValueError('unexpected HELLO reply event')
            frames.append(f)
            continue
        if line.startswith('THOR QRTR V217: '):
            if route is not None or probe is None or end or reply is not None:raise ValueError('route outside received packet')
            route=parse(line.removeprefix('THOR QRTR V217: '),
                        'type src_node src_port dst_node service instance node port'.split())
            continue
        if line.startswith('THOR QRTR V216: '):
            if probe or end:raise ValueError('duplicate/late RX summary')
            probe=parse(line.removeprefix('THOR QRTR V216: '),'credit grant_end fragments bytes complete version type length port command control'.split())
            continue
        if line.startswith('THOR IPCRTR V216: '):
            if end or head or intent_head or request_head or probe:raise ValueError('late QRTR event')
            f=dict(at_us=at,**parse(line.removeprefix('THOR IPCRTR V216: '),frame_keys+['value','chunk','left']))
            if (f['op'],f['cmd']) not in {('tx',5),('tx',6),('rx',9),('rx',12)}:raise ValueError('unexpected QRTR event')
            frames.append(f)
            continue
        if line.startswith('THOR IPCRTR V215: '):
            if end or head or intent_head or request_head:raise ValueError('request after terminal evidence')
            row=line.removeprefix('THOR IPCRTR V215: ')
            if row.startswith('request_head '):
                request_head=dict(at_us=at,**parse(row.removeprefix('request_head '),'cid size available'.split()))
                if request_head['cid']>65535:raise ValueError('invalid request CID')
            else:
                event=dict(at_us=at,**parse(row,frame_keys+['value']))
                if (event['op'],event['cmd']) not in {('rx',7),('tx',8)}:raise ValueError('invalid request evidence')
                frames.append(event)
                if len(frames)>max_frames:raise ValueError('too many frames')
            continue
        if request_head and 'THOR IPCRTR V' in line and not line.startswith(prefix+'final='):
            raise ValueError('frame after blocked request')
        if line.startswith('THOR IPCRTR V214: '):
            if end or head or intent_head:raise ValueError('unexpected INTENT data after terminal evidence')
            row=line.removeprefix('THOR IPCRTR V214: ')
            if row.startswith('intent_head '):
                intent_head=dict(at_us=at,**parse(row.removeprefix('intent_head '),'cid count available'.split()))
                if intent_head['cid']>65535:raise ValueError('invalid blocked channel ID')
            else:
                event=dict(at_us=at,**parse(row,frame_keys+['packets','intents']))
                if event['op']!='retire' or event['cmd']!=5:raise ValueError('unexpected INTENT report')
                frames.append(event)
                if len(frames)>max_frames:raise ValueError('too many frames')
            continue
        if line.startswith('THOR IPCRTR V213: '):
            if intent_head:raise ValueError('frame after blocked INTENT')
            if end:raise ValueError('foreign channel evidence after terminal state')
            row=line.removeprefix('THOR IPCRTR V213: ')
            if row.startswith('held_head '):
                if head:raise ValueError('duplicate blocked OPEN header')
                head=dict(at_us=at,**parse(row.removeprefix('held_head '),'cid len priority available'.split()))
                if any(head[k]>65535 for k in ('cid','len','priority')):raise ValueError('oversized field')
            else:
                if head:raise ValueError('frame after blocked OPEN')
                event=dict(at_us=at,**parse(row,frame_keys+['name','len','priority']))
                if event['op']!='hold' or event['cmd']!=2:raise ValueError('unexpected deferred control')
                frames.append(event)
                if len(frames)>max_frames:raise ValueError('too many frames')
            continue
        if not line.startswith(prefix):continue
        if end:raise ValueError('multiple or out-of-order terminal receipts')
        row=line[len(prefix):]
        if row.startswith('frame='):
            frames.append(dict(at_us=at,**parse(row,frame_keys)))
            if head or intent_head or len(frames)>max_frames or sum(f['op'] not in ('hold','retire') and f['cmd'] in (2,3,4,11) for f in frames)>8:raise ValueError('unexpected controls')
        elif row.startswith('final='):end=dict(at_us=at,**parse(row,final_keys))
        else:raise ValueError('unexpected IPCRTR receipt')
    if len(frames)>(max_frames if followup is not None else 38 if reply is not None else 36):raise ValueError('oversized trace')
    if max(extra,default=0)>5 and directory is None:
        raise ValueError("extended service list without directory receipt")
    if max(extra,default=0)>14 and not loc.summary: raise ValueError('extra slots without locator')
    def report(status,established=False,closed=False):
        detail={}
        services='unobserved'
        if validated_probe:
            detail['one_rx']=probe
            if query is not None:
                detail['qmi']=dict(query,status=query_status)
                if 'state_valid' in query:
                    detail['qmi']['service']='servreg-query-state'
                    detail['qmi']['domain']='msm/modem/root_pd'
                    detail['qmi']['domain_state']={0x0fffffff:'down',0x1fffffff:'up',0x2fffffff:'early-down',0x7fffffff:'uninitialized'}.get(query['state'])
                if directory is not None:
                    detail['post_qmi_directory']=directory
            if uim is not None:detail['uim']=uim
            if loc.summary is not None:detail['locator']=loc.report()
            if reply is not None:
                detail['hello_reply']=dict(reply,packet_sent=bool(reply['tx_end']),
                        peer_rx_done=bool(reply['done']),
                        status='peer-completed' if reply['done'] else 'sent-unconfirmed' if reply['tx_end'] else 'not-sent')
            if route is not None:
                detail['route']=route
                if (route['type']==4 and route['service'] and route['src_node']==route['node']!=0xffffffff
                    and route['port'] not in (0,0xffff,0xfffffffe,0xffffffff)
                    and route['src_port'] in (0xffff,0xfffffffe)):
                    services='one-peer-announcement'
            if followup is not None:
                detail['followup_rx']=followup
                if followup['valid_server']:
                    services='one-peer-announcement'
            if extra:
                detail['further_rx']=list(extra.values())
                announcements=[r for r in [followup,*extra.values()] if r['valid_server']]
                distinct={tuple(r[k] for k in ('service','instance','node','port')) for r in announcements}
                detail['distinct_servers']=len(distinct)
                if len(distinct)>1:services='multiple-peer-announcements'
        return dict(**detail,status=status,established=established,clean_close=closed,
                    qrtr_services=services,sim_and_registration='untested',
                    frames=frames,final=end,blocked_open=head,blocked_intent=intent_head,blocked_request=request_head)
    if not end:return report('partial' if frames or head or intent_head or request_head else 'unobserved')
    state=end['final']
    if state not in outcomes or end['blocked_cmd']>65535 or (state=='blocked')!=(end['blocked_cmd']!=65535):
        raise ValueError('invalid terminal state/blocked command')
    if any(end[k] not in (0,1) for k in ('established','local_ack','remote_close','close_ack')):
        raise ValueError('invalid terminal flag')
    if state=='version-unconfirmed':
        if version.get('version_agreed') or frames or head or intent_head or request_head or any(end[k] for k in final_keys if k not in ('final','blocked_cmd')):
            raise ValueError('unexpected channel state without agreement')
        return report(state)
    if not version.get('version_agreed') or not version.get('pas4',{}).get('auth_confirmed') or not version['pas4'].get('ready_observed'):
        return report('missing-version-or-pas-evidence')
    v=version['final']
    tx,rx=v['tx_head'],v['rx_tail']
    remote=None;held=set();retired=0;runs=0;refusals=0
    credit=grant=asked=used=frags=remaining=0
    done=False
    reply_end=reply_done=0
    ackend=openend=closeend=0
    ack=rc=ca=False
    last=v['at_us']
    active_intent=2
    for n,f in enumerate(frames,1):
        if n!=f['frame'] or f['at_us']<last:return report('partial')
        last=f['at_us']
        cmd,id=f['cmd'],f['cid']
        if cmd not in (2,3,4,5,6,7,8,9,11,12,14) or not 0<=id<=65535:raise ValueError('unknown command or channel ID')
        size=16 if cmd==2 else 8
        if f.get('locator'):
            dtx,drx=loc.step(f,tx,remote,rc,closeend,reply,retired,query,transfers,completed)
            tx+=dtx
            rx+=drx
        elif f.get('qmi'):
            if not query or not reply or not probe or not ack or not ackend or rc or reply_done!=14:
                raise ValueError("QMI lacks a live acknowledged channel and reusable HELLO credit")
            if f['value']!=reply['credit_id'] or f['left']:
                raise ValueError("QMI used an unproven peer intent")
            if f['op']=='tx' and cmd==9 and sent:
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
                src=followup if active_intent==2 else extra.get(active_intent)
                pd='state_valid' in query
                size=60 if pd else 44
                if (sent or closeend or id!=1 or f['chunk']!=size or reply['credit_size']<size or
                    not src or not src['valid_server'] or
                    (pd and (src['service'],src['instance'])!=(66,0xb401)) or
                    (not pd and (src['service']!=43 or src['instance']&255!=2)) or
                    (src['node'],src['port'])!=(query['peer_node'],query['peer_port']) or
                    not transfers[active_intent].done or query['source_intent']!=active_intent or active_intent>4 or
                    query['send_tail']!=tx or query['send_tail']<transfers[active_intent].done_end):
                    raise ValueError("QMI route, previous RX_DONE or request credit not proven")
                tx+=16+((size+7)&~7)
                sent=tx
            elif f['op']=='rx' and cmd in (6,14):
                if not sent or completed or id!=remote or f['chunk']:
                    raise ValueError("QMI completion without matching live request")
                completed=cmd
                rx+=8
            else:raise ValueError("unsupported QMI transport event")
        elif f.get('followup'):
            if followup is None:
                raise ValueError('follow-up transfer lacks its summary')
            intent=f.get('intent',2)
            if f.get('grant_tail') and (f['op'],cmd)!=('rx',7):
                raise ValueError('peer tail attached to a non-request')
            if intent!=active_intent:
                previous_rx=transfers[active_intent]
                tail_before_request=f.get('grant_tail',0)
                if sent and tail_before_request!=tx:raise ValueError('new grant before query drain')
                if tail_before_request&7 or not previous_rx.done_end<=tail_before_request<=tx:
                    raise ValueError('peer has not consumed previous RX_DONE before next credit')

                previous_summary=followup if active_intent==2 else extra.get(active_intent)
                response=directory['response'] if directory else 0
                after_reply=sent and query and response and response==query['response_intent']
                if intent>5 and (not after_reply or intent>response+8+int(uim is not None)+4*int(1 in loc.sent)):
                    raise ValueError('unproven directory extent')
                via_response=after_reply and (active_intent==response or (u_sent and active_intent==uim["response"]) or active_intent in loc.received)
                if (intent!=active_intent+1 or (f['op'],cmd)!=('rx',7) or
                    not previous_rx.done or not previous_summary or not (previous_summary['valid_server'] or via_response) or
                    closeend or rc or intent not in extra):
                    raise ValueError('new credit without completed preceding peer service')
                active_intent=intent
                capacity=160 if sent and query and (not query['response_intent'] or intent<=query['response_intent']) else 64
                if 1 in loc.sent and 3 not in loc.sent:capacity=128
                if u_sent and (not uim['response'] or intent<=uim['response']):capacity=504
                transfers[intent]=FollowupRx(intent,capacity)
            dtx,drx=transfers[intent].step(f,frames[n-2] if n>=2 else {},frames[n] if n<len(frames) else {},
                                tx,remote,reply_done,rc,closeend)
            tx+=dtx
            rx+=drx
            if intent in loc.queries and (f['op'],cmd)==('tx',6):
                loc.receive(intent,extra[intent],route,reply['local'])
        elif f['op']=='retire':
            if (cmd!=5 or id!=remote or not ((closeend or probe) and ack and ackend) or rc or
                not 1<=f.get('packets',0)<=f.get('intents',0)<=64-retired or runs>=8 or
                (n>1 and frames[n-2]['op']=='retire')):
                raise ValueError('unproven closing-channel INTENT')
            rx+=8*(f['packets']+f['intents'])
            retired+=f['intents'];runs+=1
        elif f['op']=='hold':
            if ('name' not in f or cmd!=2 or id in held or id==remote or len(held)>=4 or
                f['name']=='IPCRTR' or not re.fullmatch(r'[!-~]{1,63}',f['name']) or
                len(f['name'])+1!=f['len'] or f['priority']>65535):
                raise ValueError('invalid retained OPEN')
            held.add(id)
            rx+=8+((f['len']+7)//8)*8
        elif f['op']=='tx':
            tx+=72 if cmd==9 else 16 if cmd==5 else size
            previous=frames[n-2] if n>=2 else {}
            if cmd==9:
                if (not reply or not route or not probe or not done or not ack or not ackend or rc or closeend or
                    id!=1 or reply_end or f.get('value')!=reply['credit_id'] or f.get('chunk')!=52 or f.get('left')!=0 or
                    not 0<reply['credit_frame']<n or frames[reply['credit_frame']-1]['op']!='retire' or
                    reply['credit_size']<52 or route['type']!=2 or probe['control']!=2 or
                    route['src_port']!=0xfffffffe or probe['port']!=0xfffffffe or
                    route['src_node'] in (reply['local'],0xfffffffe,0xffffffff) or
                    route['dst_node'] not in (reply['local'],0xffffffff)):
                    raise ValueError('HELLO reply lacks peer route, open channel, or advertised receive intent')
                reply_end=tx
            elif cmd==5:
                if (not probe or not ack or not ackend or closeend or rc or credit or id!=1 or
                    (previous.get('op'),previous.get('cmd'))!=('rx',7) or
                    f['value']!=asked or not 0<asked<=64 or f['left'] or f['chunk']):raise ValueError('unproven local credit')
                credit=asked
            elif cmd==8 and f.get('value')==1:
                if (not probe or id!=1 or not credit or grant or
                    (previous.get('op'),previous.get('cmd'))!=('tx',5)):raise ValueError('unproven grant')
                grant=tx
            elif cmd==6:
                if (not probe or id!=1 or done or not used or remaining or
                    previous.get('cmd') not in (9,12) or previous['op']!='rx' or
                    f['value']!=1 or f['chunk'] or f['left']):raise ValueError('unproven RX_DONE')
                done=True
            elif cmd==8:
                if (f.get('value')!=0 or id!=1 or n<2 or
                        (frames[n-2]['op'],frames[n-2]['cmd'])!=('rx',7)):
                    raise ValueError('invalid intent request refusal')
                refusals+=1
            elif cmd==2 and id==1 and not openend and not rc:openend=tx
            elif cmd==4 and id==remote and not ackend:ackend=tx
            elif cmd==3 and id==1 and openend and not closeend and (rc or (ack and ackend)):closeend=tx
            elif cmd==11 and id==remote and rc and n>=2 and frames[n-2]['op']=='rx' and frames[n-2]['cmd']==3:pass
            else:raise ValueError('invalid local transfer')
        elif f['op']=='rx':
            rx+=size
            if cmd in (6,14):
                if (not reply or not reply_end or reply_done or rc or id!=remote or
                    f.get('value')!=reply['credit_id'] or f.get('chunk')!=0 or f.get('left')!=0):
                    raise ValueError('peer completion does not match the outbound HELLO')
                reply_done=cmd
            elif cmd in (9,12):
                nbytes=f['chunk']; left=f['left']
                if (not probe or not grant or id!=remote or rc or done or f['value']!=1 or
                    not 0<nbytes<=credit-used or left>credit-used-nbytes or frags>=4 or
                    (left and frags+1==4) or (cmd!=9 if not frags else cmd!=12 or nbytes+left!=remaining)):
                    raise ValueError('invalid GLINK fragment')
                rx+=8+((nbytes+7)//8)*8
                used+=nbytes;frags+=1;remaining=left
                if not left and (n==len(frames) or (frames[n]['op'],frames[n]['cmd'])!=('tx',6)):return report('partial')
            elif cmd==7 and not closeend:
                if (not probe or id!=remote or not ack or not ackend or rc or credit or
                    not 0<f.get('value',0)<=64):raise ValueError('invalid receiver-side request')
                asked=f['value']
                if n==len(frames) or (frames[n]['op'],frames[n]['cmd'])!=('tx',5):return report('partial')
            elif cmd==7:
                if (not f.get('value') or id!=remote or not (closeend and ack and ackend) or
                        rc or ca or refusals>=4):
                    raise ValueError('invalid closing intent request')
                if n==len(frames) or (frames[n]['op'],frames[n]['cmd'])!=('tx',8):
                    return report('partial')
            elif cmd==2 and remote is None and id not in held and not closeend:remote=id
            elif cmd==4 and id==1 and openend and not ack:ack=True
            elif cmd==3 and remote==id and not rc:rc=True
            elif cmd==11 and id==1 and closeend and not ca:ca=True
            else:raise ValueError('invalid peer transfer')
            if cmd in (2,3) and (n==len(frames) or
                 (frames[n]['op'],frames[n]['cmd'],frames[n]['cid'])!=('tx',4 if cmd==2 else 11,id)):
                return report('partial')
        else:raise ValueError('invalid transfer direction')
        if f['tx_head']!=tx or f['rx_tail']!=rx:return report('partial')
    if probe:
        if (probe['credit'],probe['grant_end'],probe['fragments'],probe['bytes'],probe['complete'])!=(credit,grant,frags,used,int(done)):
            raise ValueError('summary contradicts transport')
        valid=(done and used==52 and probe['version']==1 and probe['length']==20 and
               probe['port'] in (0xfffffffe,0xffff) and 2<=probe['type']<=11 and probe['type']==probe['command'])
        if (probe['control']!=(probe['type'] if valid else 0) or
            (used<32 and any(probe[k] for k in ('version','type','length','port'))) or
            (used<36 and probe['command'])):raise ValueError('unproven QRTR classification')
        if route is not None and (not valid or not done or route['type']!=probe['control'] or
            (route['type']!=4 and any(route[k] for k in ('service','instance','node','port')))):
            raise ValueError('route has no matching full control message')
    if reply is not None:
        if reply['local']!=1 or not last<=reply_at<=end['at_us']:
            raise ValueError('unproven Thor AP address or time regression')
        frame=reply['credit_frame']
        if frame:
            if frame>len(frames) or frames[frame-1]['op']!='retire' or reply['credit_size']<52:
                raise ValueError('no prior usable peer receive intent')
        elif reply['credit_id'] or reply['credit_size']:
            raise ValueError('credit recorded without a peer intent')
        if (reply['tx_end'],reply['done'])!=(reply_end,reply_done):
            raise ValueError('HELLO reply summary contradicts transport')
        if probe['control'] and route is None:
            raise ValueError('classified control has no peer route')
    if end['at_us']<last:raise ValueError('time regression')
    if (end['tx_head'],end['rx_tail'],end['rcid'],end['local_ack'],end['remote_close'],end['close_ack'])!=(tx,rx,remote if remote is not None else 0,int(ack),int(rc),int(ca)):
        return report('partial')
    tail,rx_head=end['tx_tail'],end['rx_head']
    if (tail|rx_head)&7 or not v['tx_tail']<=tail<=tx<16384 or not max(rx,v['rx_head'])<=rx_head<16384:
        raise ValueError('inconsistent FIFO positions')
    if reply_done and tail<reply_end:raise ValueError('peer completion predates HELLO consumption')
    if used and tail<grant:raise ValueError('data precedes grant consumption')
    if followup is not None:
        if not reply_at<=follow_at<=end['at_us']:
            raise ValueError('follow-up summary outside HELLO and terminal receipts')
        next_rx.check_summary(followup,route,reply['local'],tail)
    if set(extra)!=set(transfers)-{2}:raise ValueError('unused extra receipt')
    previous_time=follow_at
    for intent,row in extra.items():
        if not previous_time<=extra_times[intent]<=end['at_us'] or tail<transfers[intent-1].done_end:
            raise ValueError('extra intent time or prior RX_DONE consumption inconsistent')
        transfers[intent].check_summary(row,route,reply['local'],tail)
        previous_time=extra_times[intent]
    if query is not None:
        if previous_time is None or not previous_time<=query_at<=end['at_us']:
            raise ValueError("QMI summary time outside event sequence")
        query_status=check_qmi(query,sent,completed,extra,tail)
    if directory is not None:
        response=query['response_intent']
        after=[r for i,r in extra.items() if response and i>response]
        if (directory_at<query_at or directory_at>end['at_us'] or directory['response']!=response or
            directory['grants']!=len(after) or len(after)>8+int(uim is not None)+4*int(1 in loc.sent) or
            directory['announcements']!=sum(r['valid_server'] for r in after)):
            raise ValueError("post-QMI directory counters/route/time inconsistent")
    loc.check(tail,max(last,directory_at or 0),end['at_us'])
    if uim is not None:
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
    if ack and tail<openend or ca and tail<closeend:raise ValueError('ACK predates remote consumption')
    if head and (state!='blocked' or end['blocked_cmd']!=2 or head['available']!=end['rx_head']-rx or
                 head['available']<8 or not last<=head['at_us']<=end['at_us']):
        raise ValueError('blocked OPEN metadata inconsistent with RX head')
    if intent_head and (state!='blocked' or end['blocked_cmd']!=5 or
            intent_head['available']!=end['rx_head']-rx or intent_head['available']<8 or
            not last<=intent_head['at_us']<=end['at_us']):
        raise ValueError('blocked INTENT metadata inconsistent with channel terminal')
    if request_head and (state!='blocked' or end['blocked_cmd']!=7 or
            request_head['available']!=end['rx_head']-rx or request_head['available']<8 or
            not last<=request_head['at_us']<=end['at_us']):
        raise ValueError('inconsistent blocked intent request header')
    if refusals and (not end['established'] or tail<closeend):
        raise ValueError('refusal has no drained local CLOSE')
    established=bool(end['established'])
    if retired and not established:raise ValueError('retired INTENT for an unconfirmed channel')
    if established and not (ack and remote is not None and ackend and tail>=ackend):
        raise ValueError('open confirmation has no bilateral acknowledgement')
    if state=='closed' and not (established and rc and ca and tail==tx):
        raise ValueError('close confirmation has an unfinished half')
    if state=='peer-closed-early' and (established or not rc or (openend and not ca) or tx!=tail):
        raise ValueError('early close confirmation inconsistent')
    validated_probe=probe is not None
    return report(state,established,state=='closed')

def verify(capture,boot):
    vr=v209['verify'](capture,boot)
    clock=v209['clock']
    lines,latest,later=clock['console'](capture,clock['common']['records_for'](capture),boot)
    if not latest or set(latest.values())!={boot} or later:raise ValueError('mixed boot evidence')
    report=analyze(lines,vr)
    return dict(boot=boot,**report,version=vr['status'],pas4=vr.get('pas4',{}))
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('capture',type=Path);ap.add_argument('boot',type=UUID)
    a=ap.parse_args()
    try: out=verify(a.capture,str(a.boot).upper())
    except (ValueError,OSError,KeyError) as e:out=dict(status='bad-receipt',error=str(e),established=False)
    print(json.dumps(out,indent=2))
    raise SystemExit(0 if out.get('clean_close') else 3 if out['status']=='bad-receipt' else 2)
