from pathlib import Path
from shutil import copyfile
w=Path(__file__).resolve().parent
base=w.parent/'v218-unified'
dir=Path('device/drivers/PongPower')
def edit(n, pairs):
 s=(base/dir/n).read_text()
 for old,new in pairs:
  assert s.count(old)==1,(n,old,s.count(old))
  s=s.replace(old,new)
 (w/dir/n).write_text(s)
edit('ThorQrtrProbe.h', [('MaxFragments=4, LocalIntent=1;', 'MaxFragments=4, LocalIntent=1, FollowupIntent=2;'),('    bool fits(','''    // Accept only an announcement for an endpoint on the directly identified peer.
    bool peerServer(uint32_t local,uint32_t peer) const {
        return control()==4 && local!=Broadcast && local!=ControlPort && peer!=local &&
               peer!=Broadcast && peer!=ControlPort && word(8)==peer && word(12)==ControlPort &&
               (word(24)==local || word(24)==Broadcast) && word(28)==ControlPort &&
               word(16)==0 && word(36)!=0 && word(44)==peer && word(48)!=0 && word(48)<ControlPort;
    }
    bool fits(''')])
edit('ThorMssChannel.h',[
 ('2*MaxRefusals+6+ThorQrtrProbe::MaxFragments;', '2*MaxRefusals+10+2*ThorQrtrProbe::MaxFragments;'),
 ('    uint32_t value{};', '    uint32_t value{};\n    bool followup{};'),
 ('    ThorQrtrProbe::Receiver one{};', '    ThorQrtrProbe::Receiver one{}, followup{};'),
 ('    const bool listen=one.selected && !one.stop && (!one.completed || replyWindow) &&','''    // A second, distinct nonreusable local buffer is available only after
    // the peer has confirmed consumption of our HELLO using its own intent.
    const bool next=s.followup.selected && s.replyDone;
    auto &receiver=next ? s.followup : one;
    const auto localIntent=next ? ThorQrtrProbe::FollowupIntent : ThorQrtrProbe::LocalIntent;
    const bool listen=one.selected && !one.stop && (!receiver.completed || replyWindow) &&'''),
 ('    if (one.grantPending) {\n','    if (receiver.grantPending) {\n'),
 ('if (!one.selected || !one.grantEnd || one.completed || s.remoteClose || id!=s.remoteId ||\n                packet.param!=ThorQrtrProbe::LocalIntent || !one.fits(', 'if (!one.selected || !receiver.grantEnd || receiver.completed || s.remoteClose || id!=s.remoteId ||\n                packet.param!=localIntent || !receiver.fits('),
 ('if (tail<one.grantEnd)', 'if (tail<receiver.grantEnd)'),
 ('id==s.remoteId && packet.param && !one.size &&','id==s.remoteId && packet.param && !receiver.size &&'),
 ('// Re-enter the known close path. No grant for an oversized or second request.', '// Re-enter the close path for an oversized or additional request.'),
 ('            if (packet.cmd()==IntentReq || packet.cmd()==Done || packet.cmd()==DoneReuse) event.value=packet.param;', '''            if (packet.cmd()==IntentReq || packet.cmd()==Done || packet.cmd()==DoneReuse) event.value=packet.param;
            event.followup=next && ((packet.cmd()==IntentReq && tx==Intent) ||
                                    packet.cmd()==Data || packet.cmd()==DataCont);'''),
 ('''one.bytes[one.used+i]=packet.octet(8+i);
                one.used+=event.intentCount;
                one.remaining=event.intentPackets;
                ++one.fragments;
                one.completed=!one.remaining;''','''receiver.bytes[receiver.used+i]=packet.octet(8+i);
                receiver.used+=event.intentCount;
                receiver.remaining=event.intentPackets;
                ++receiver.fragments;
                receiver.completed=!receiver.remaining;'''),
 ('tx==IntentReqAck && one.grantPending','tx==IntentReqAck && receiver.grantPending'),
 ('if (tx==Done) param=ThorQrtrProbe::LocalIntent;', 'if (tx==Done) param=localIntent;'),
 ('p.write(at+12,ThorQrtrProbe::LocalIntent);','p.write(at+12,localIntent);'),
 ('''        if (tx==Intent) {
            one.size=packet.param;
            one.grantPending=true;''','''        event.followup=next && (tx==Done || tx==Intent || (tx==IntentReqAck && receiver.grantPending));
        if (tx==Intent) {
            receiver.size=packet.param;
            receiver.grantPending=true;'''),
 ('if (one.grantPending) { one.grantPending=false; one.grantEnd=s.txHead; }', 'if (receiver.grantPending) { receiver.grantPending=false; receiver.grantEnd=s.txHead; }'),
 ])
edit('ThorMssVersionKernel.inc',[
 ('        uint64_t receiveDeadline=0;', '''        channel.followup.selected=channel.one.selected && channel.localNode!=ThorQrtrProbe::Broadcast &&
                                  pasGlinkFlag("thor-qrtr-rx-followup");
        uint64_t receiveDeadline=0;'''),
 ('            if ((event.tx && event.cmd==ThorMssChannel::Data)', '''            if (event.followup) {
                IOLog("THOR IPCRTR V219: frame=%u op=%s cmd=%u cid=%u value=%u chunk=%u left=%u tx_head=%u rx_tail=%u\\n",
                      i+1,event.tx?"tx":"rx",event.cmd,event.cid,event.value,event.intentCount,event.intentPackets,event.txHead,event.rxTail);
                continue;
            }
            if ((event.tx && event.cmd==ThorMssChannel::Data)'''),
 ('        if (channel.sawBlockedRequest)', '''        if (channel.followup.selected) {
            const auto &q=channel.followup;
            const bool hdr=q.used>=32;
            const auto control=q.control();
            const bool server=control==4;
            IOLog("THOR QRTR V219: credit=%u grant_end=%u fragments=%u bytes=%u complete=%u version=%u type=%u length=%u src_node=%u src_port=%u dst_node=%u dst_port=%u confirm=%u command=%u control=%u service=%u instance=%u node=%u port=%u valid_server=%u\\n",
                  q.size,q.grantEnd,q.fragments,q.used,unsigned(q.completed),hdr?q.word(0):0,hdr?q.word(4):0,hdr?q.word(20):0,
                  hdr?q.word(8):0,hdr?q.word(12):0,hdr?q.word(24):0,hdr?q.word(28):0,hdr?q.word(16):0,
                  q.used>=36?q.word(32):0,control,server?q.word(36):0,server?q.word(40):0,
                  server?q.word(44):0,server?q.word(48):0,unsigned(channel.replyDone && q.peerServer(channel.localNode,channel.one.word(8))));
        }
        if (channel.sawBlockedRequest)''')
 ])
p=w.parent/'v218-cell-work/tests/verify.py';s=p.read_text().replace("v217-unified","v218-unified").replace("0001-qrtr-hello-reply.patch","0001-qrtr-followup.patch").replace("b'THOR IPCRTR V218: frame='","b'THOR IPCRTR V218: frame=',b'THOR IPCRTR V219: frame=',b'THOR QRTR V219: credit='")
(w/'tests/verify.py').write_text(s)
