"""Reads after the AP HELLO require a fresh, peer-requested local intent."""
class FollowupRx:
    def __init__(self):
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
            return other.get('followup') and (other.get('op'),other.get('cmd'))==(direction,code)
        if change==('rx',7):
            if self.request or not 0<value<=64 or not is_event(after,'tx',5):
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
            if (value!=2 or self.done or not self.used or self.remaining or 
                not (is_event(previous,'rx',9) or is_event(previous,'rx',12))):
                raise ValueError('follow-up RX_DONE is not for last fragment of local intent 2')
            self.done=True
            return 8,0
        if (not self.grant or self.done or value!=2 or not 0<count<=self.credit-self.used or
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
