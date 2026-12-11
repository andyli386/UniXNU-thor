from pathlib import Path
p=Path('device/drivers/PongPower')
def rep(file,a,b):
 f=p/file;s=f.read_text();assert s.count(a)==1,a;f.write_text(s.replace(a,b))
f='ThorMssChannel.h'
rep(f,'constexpr unsigned MaxRecords=','''// Up to three further, peer-initiated announcements within the original receive deadline.
constexpr unsigned MaxServicePackets=3;
constexpr unsigned MaxRecords=MaxServicePackets*(4+ThorQrtrProbe::MaxFragments)+''')
rep(f,'    bool followup{};','    bool followup{};\n    uint8_t serviceIntent{};')
rep(f,'    ThorQrtrProbe::Receiver one{}, followup{};','''    ThorQrtrProbe::Receiver one{}, followup{}, services[MaxServicePackets]{};
    bool serviceWindow{};''')
rep(f,'''    auto &receiver=next ? s.followup : one;
    const auto localIntent=next ? ThorQrtrProbe::FollowupIntent : ThorQrtrProbe::LocalIntent;''','''    auto *current=next ? &s.followup : &one;
    unsigned localIntent=next ? ThorQrtrProbe::FollowupIntent : ThorQrtrProbe::LocalIntent;
    // A previously verified on-peer announcement opens only the next bounded
    // receive slot. Every slot owns a distinct, non-reusable local intent.
    if (next && s.serviceWindow) {
        for (auto &slot : s.services) {
            if (!current->peerServer(s.localNode,one.word(8))) break;
            current=&slot;
            ++localIntent;
        }
    }
    auto &receiver=*current;
    const bool serviceSlot=localIntent>ThorQrtrProbe::FollowupIntent;''')
rep(f,'''                tx=Intent; cid=LocalId; break;''','''                // The previous packet was returned without reuse. Observe peer
                // consumption of our RX_DONE before publishing another buffer.
                if (serviceSlot && tail<s.txHead) return Result::Waiting;
                tx=Intent; cid=LocalId; break;''')
rep(f,'''                                    packet.cmd()==Data || packet.cmd()==DataCont);
            if''','''                                    packet.cmd()==Data || packet.cmd()==DataCont);
            if (event.followup && serviceSlot) event.serviceIntent=uint8_t(localIntent);
            if''')
rep(f,'''        if (tx==Intent) {
            receiver.size''','''        if (event.followup && serviceSlot) event.serviceIntent=uint8_t(localIntent);
        if (tx==Intent) {
            receiver.size''')
f='ThorMssVersionKernel.inc'
rep(f,'''        uint64_t receiveDeadline=0;''','''        channel.serviceWindow=channel.followup.selected && pasGlinkFlag("thor-qrtr-service-window");
        uint64_t receiveDeadline=0;''')
rep(f,'''            if (event.followup) {''','''            if (event.serviceIntent) {
                IOLog("THOR IPCRTR V221: frame=%u op=%s cmd=%u cid=%u value=%u chunk=%u left=%u tx_head=%u rx_tail=%u intent=%u\\n",
                      i+1,event.tx?"tx":"rx",event.cmd,event.cid,event.value,event.intentCount,event.intentPackets,
                      event.txHead,event.rxTail,unsigned(event.serviceIntent));
                continue;
            }
            if (event.followup) {''')
rep(f,'''        if (channel.sawBlockedRequest)''','''        for (unsigned i=0;i<ThorMssChannel::MaxServicePackets && channel.services[i].size;++i) {
            const auto &q=channel.services[i];
            const bool hdr=q.used>=32;
            const unsigned control=q.control();
            const bool server=control==4;
            IOLog("THOR QRTR V221: intent=%u credit=%u grant_end=%u fragments=%u bytes=%u complete=%u version=%u type=%u length=%u src_node=%u src_port=%u dst_node=%u dst_port=%u confirm=%u command=%u control=%u service=%u instance=%u node=%u port=%u valid_server=%u\\n",
                  ThorQrtrProbe::FollowupIntent+1+i,q.size,q.grantEnd,q.fragments,q.used,unsigned(q.completed),
                  hdr?q.word(0):0,hdr?q.word(4):0,hdr?q.word(20):0,hdr?q.word(8):0,hdr?q.word(12):0,
                  hdr?q.word(24):0,hdr?q.word(28):0,hdr?q.word(16):0,q.used>=36?q.word(32):0,control,
                  server?q.word(36):0,server?q.word(40):0,server?q.word(44):0,server?q.word(48):0,
                  unsigned(channel.replyDone && q.peerServer(channel.localNode,channel.one.word(8))));
        }
        if (channel.sawBlockedRequest)''')
