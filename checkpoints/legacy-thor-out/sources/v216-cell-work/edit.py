from pathlib import Path
O=Path(__file__).resolve().parent
P=O/'device/drivers/PongPower'
p=P/'ThorMssChannel.h';t=(O.parent/'v215-unified/device/drivers/PongPower'/p.name).read_text()
def sub(a,b):
 global t
 assert t.count(a)==1,a
 t=t.replace(a,b)
sub('#include "ThorMssVersion.h"','#include "ThorMssVersion.h"\n#include "ThorQrtrProbe.h"')
sub('IntentReqAck=8, CloseAck=11','IntentReqAck=8, Done=6, Data=9, CloseAck=11, DataCont=12')
sub('MaxIntentRuns+2*MaxRefusals','MaxIntentRuns+2*MaxRefusals+4+ThorQrtrProbe::MaxFragments')
sub('struct Session {','struct Session {\n    ThorQrtrProbe::Receiver one{};')
sub('return s.established && s.closeEnd && !s.remoteClose','return s.established && (s.closeEnd || s.one.selected) && !s.remoteClose')
sub('    if (avail<8+payload)', '''    else if ((packet.cmd()==Data || packet.cmd()==DataCont) && s.one.selected) {
        if (avail<16) { packet.length=0; return packet; }
        const uint32_t n=p.read(at+8);
        // For an impossible length read only the header, and reject it in step.
        payload=8+(n<=ThorQrtrProbe::Capacity ? ((n+7u)&~7u) : 0);
    }
    if (avail<8+payload)''')
sub('if (!s.closeEnd && s.openEnd && (s.established || s.remoteClose)) {','''auto &one=s.one;
    const bool listen=one.selected && !one.stop && !one.completed && !s.closeEnd && !s.remoteClose;
    if (one.grantPending) {
        tx=IntentReqAck; cid=LocalId;
    } else if (!s.closeEnd && s.openEnd && ((s.established && !listen) || s.remoteClose)) {''')
sub('        case IntentReq:\n', '''        case Data: case DataCont:
            if (!one.selected || !one.grantEnd || one.completed || s.remoteClose || id!=s.remoteId ||
                packet.param!=ThorQrtrProbe::LocalIntent || !one.fits(packet.cmd(),packet.body[0],packet.body[1])) {
                s.blockedCmd=uint16_t(packet.cmd()); return Result::Blocked;
            }
            if (tail<one.grantEnd) return Result::Waiting;
            if (!packet.body[1]) { tx=Done; cid=LocalId; }
            break;
        case IntentReq:
            if (listen && s.established && id==s.remoteId && packet.param && !one.size &&
                packet.param<=ThorQrtrProbe::Capacity) {
                tx=Intent; cid=LocalId; break;
            }
            if (listen && s.established && id==s.remoteId && packet.param) {
                // Re-enter the known close path. No grant for an oversized or second request.
                one.stop=true;
                return Result::Waiting;
            }
''')
sub('const uint32_t txBytes=tx==Open ? 16','const uint32_t txBytes=(tx==Open || tx==Intent) ? 16')
sub('const bool merge=retire && s.count && s.log[s.count-1].cmd==Intent;','const bool merge=retire && s.count && !s.log[s.count-1].tx && s.log[s.count-1].cmd==Intent;')
sub('            if (packet.cmd()==IntentReq) s.log[s.count-1].value=packet.param;', '''            auto &event=s.log[s.count-1];
            if (packet.cmd()==IntentReq) event.value=packet.param;
            if (packet.cmd()==Data || packet.cmd()==DataCont) {
                event.value=packet.param;
                event.intentCount=packet.body[0];
                event.intentPackets=packet.body[1];
                for (unsigned i=0;i<event.intentCount;i++) one.bytes[one.used+i]=packet.octet(8+i);
                one.used+=event.intentCount;
                one.remaining=event.intentPackets;
                ++one.fragments;
                one.completed=!one.remaining;
            }''')
sub('        p.write(at+4,tx==Open?7:0);', '''        uint32_t param=0;
        if (tx==Open) param=7;
        if (tx==Intent || (tx==IntentReqAck && one.grantPending)) param=1;
        if (tx==Done) param=ThorQrtrProbe::LocalIntent;
        p.write(at+4,param);
        if (tx==Intent) {
            p.write(at+8,packet.param);
            p.write(at+12,ThorQrtrProbe::LocalIntent);
        }''')
sub('        switch(tx) {','''        auto &event=s.log[s.count-1];
        if (tx==Intent) {
            one.size=packet.param;
            one.grantPending=true;
            event.value=packet.param;
        }
        if (tx==Done) event.value=param;
        switch(tx) {''')
sub('case IntentReqAck:++s.refusals;break;','''case IntentReqAck:
            event.value=param;
            if (one.grantPending) { one.grantPending=false; one.grantEnd=s.txHead; }
            else ++s.refusals;
            break;''')
p.write_text(t)
p=P/'ThorMssVersionKernel.inc';t=(O.parent/'v215-unified/device/drivers/PongPower'/p.name).read_text()
sub('        channelResult=Result::Timeout;','''        channel.one.selected=pasGlinkFlag("thor-qrtr-rx-one");
        uint64_t receiveDeadline=0;
        clock_interval_to_deadline(150,NSEC_PER_MSEC,&receiveDeadline);
        channelResult=Result::Timeout;''')
sub('            const auto result=step(channel,session,port);','''            if (channel.one.selected && mach_absolute_time()>=receiveDeadline) channel.one.stop=true;
            const auto result=step(channel,session,port);''')
sub('            if (event.cmd==ThorMssChannel::Intent) {','''            if ((event.tx && event.cmd==ThorMssChannel::Intent) || event.cmd==ThorMssChannel::Done ||
                event.cmd==ThorMssChannel::Data || event.cmd==ThorMssChannel::DataCont) {
                IOLog("THOR IPCRTR V216: frame=%u op=%s cmd=%u cid=%u value=%u chunk=%u left=%u tx_head=%u rx_tail=%u\\n",
                      i+1,event.tx?"tx":"rx",event.cmd,event.cid,event.value,event.intentCount,event.intentPackets,event.txHead,event.rxTail);
                continue;
            }
            if (event.cmd==ThorMssChannel::Intent) {''')
sub('        if (channel.sawBlockedRequest)','''        if (channel.one.selected) {
            const auto &q=channel.one;
            IOLog("THOR QRTR V216: credit=%u grant_end=%u fragments=%u bytes=%u complete=%u version=%u type=%u length=%u port=%u command=%u control=%u\\n",
                  q.size,q.grantEnd,q.fragments,q.used,unsigned(q.completed),q.used>=32?q.word(0):0,
                  q.used>=32?q.word(4):0,q.used>=32?q.word(20):0,q.used>=32?q.word(28):0,
                  q.used>=36?q.word(32):0,q.control());
        }
        if (channel.sawBlockedRequest)''')
p.write_text(t)
