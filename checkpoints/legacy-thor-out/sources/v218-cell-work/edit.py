from pathlib import Path
import shutil
b=Path('../v217-unified/device/drivers/PongPower')
root=Path('device/drivers/PongPower')
def sub(a,b):
 global t
 assert t.count(a)==1,a
 t=t.replace(a,b)
n='ThorQrtrProbe.h';t=(b/n).read_text()
sub('// No QRTR data is transmitted by this one-packet receiver.', '''constexpr uint32_t Broadcast=0xffffffffu, ControlPort=0xfffffffeu;
constexpr unsigned HelloBytes=52;
// Socket address is configured from Thor's stock AF_QIPCRTR getsockname result.''')
sub('    bool fits(unsigned cmd', '''    bool addressedHello(uint32_t local) const {
        return local!=Broadcast && local!=ControlPort && control()==2 && word(8)!=Broadcast &&
               word(8)!=local && word(8)!=ControlPort && word(12)==ControlPort && word(28)==ControlPort &&
               (word(24)==local || word(24)==Broadcast) && word(16)==0;
    }
    bool fits(unsigned cmd''')
(root/n).write_text(t)
n='ThorMssChannel.h';t=(b/n).read_text()
sub('DataCont=12 }','DataCont=12, DoneReuse=14 }')
sub('MaxRefusals+4+','MaxRefusals+6+')
sub('    ThorQrtrProbe::Receiver one{};', '''    ThorQrtrProbe::Receiver one{};
    uint32_t localNode{ThorQrtrProbe::Broadcast};
    uint32_t peerIntent{}, peerCapacity{}, creditFrame{}, replyEnd{};
    unsigned replyDone{};''')
sub('    const bool listen=one.selected && !one.stop && !one.completed && !s.closeEnd && !s.remoteClose;', '''    const bool replyWindow=one.completed && one.addressedHello(s.localNode) && s.peerCapacity && !s.replyDone;
    const bool listen=one.selected && !one.stop && (!one.completed || replyWindow) &&
                      !s.closeEnd && !s.remoteClose;''')
sub('    } else if (r.cursor[2]!=r.cursor[3])', '''    } else if (listen && replyWindow && !s.replyEnd && r.cursor[2]==r.cursor[3]) {
        // Use one of the peer's advertised intents only after it read our RX_DONE.
        if (tail!=s.txHead) return Result::Waiting;
        tx=Data; cid=LocalId;
    } else if (r.cursor[2]!=r.cursor[3])''')
sub('        case Data: case DataCont:', '''        case Done: case DoneReuse:
            if (!s.replyEnd || s.replyDone || id!=s.remoteId || packet.param!=s.peerIntent || s.remoteClose) {
                s.blockedCmd=uint16_t(packet.cmd()); return Result::Blocked;
            }
            if (tail<s.replyEnd) return Result::Waiting;
            break;
        case Data: case DataCont:''')
sub('                one.stop=true;\n                return Result::Waiting;', '''                one.stop=true;
                return Result::Waiting;''')
sub('const uint32_t txBytes=(tx==Open', 'const uint32_t txBytes=tx==Data ? 72 : (tx==Open')
sub('            for (unsigned i=0;i<packet.param;i++)\n                s.retiredIds[s.retiredCount++]=packet.body[2*i+1];', '''            for (unsigned i=0;i<packet.param;i++) {
                const uint32_t capacity=packet.body[2*i], intent=packet.body[2*i+1];
                s.retiredIds[s.retiredCount++]=intent;
                if (s.localNode!=ThorQrtrProbe::Broadcast && !s.replyEnd && capacity>=ThorQrtrProbe::HelloBytes &&
                    (!s.peerCapacity || capacity<s.peerCapacity)) {
                    s.peerCapacity=capacity; s.peerIntent=intent; s.creditFrame=s.count+unsigned(!merge);
                }
            }''')
sub('            if (packet.cmd()==IntentReq) event.value=packet.param;', '''            if (packet.cmd()==IntentReq || packet.cmd()==Done || packet.cmd()==DoneReuse) event.value=packet.param;''')
sub('        case Open:s.remoteId=', '''        case Done: case DoneReuse:s.replyDone=packet.cmd();break;
        case Open:s.remoteId=''')
sub('        if (tx==Done) param=ThorQrtrProbe::LocalIntent;', '''        if (tx==Done) param=ThorQrtrProbe::LocalIntent;
        if (tx==Data) param=s.peerIntent;''')
sub('        if (tx==Open) {\n            // NUL', '''        if (tx==Data) {
            // GLINK chunk/remaining, QRTR v1 header, HELLO command, zeroed union and alignment.
            const uint32_t body[]={ThorQrtrProbe::HelloBytes,0,
                1,2,s.localNode,ThorQrtrProbe::ControlPort,0,20,one.word(8),one.word(12),2,0,0,0,0,0};
            static_assert(sizeof(body)+8==72,"GLINK QRTR frame size");
            for (unsigned i=0;i<sizeof(body)/sizeof(body[0]);++i) p.write(at+8+i*4,body[i]);
        }
        if (tx==Open) {
            // NUL''')
sub('        if (tx==Done) event.value=param;', '''        if (tx==Done) event.value=param;
        if (tx==Data) {
            event.value=param; event.intentCount=ThorQrtrProbe::HelloBytes;
            s.replyEnd=s.txHead;
        }''')
(root/n).write_text(t)
n='ThorMssVersionKernel.inc';t=(b/n).read_text()
sub('static bool pasGlinkFlag(const char *name)','static uint32_t pasGlinkValue(const char *name,uint32_t fallback)')
sub('    uint32_t value=0;', '    uint32_t value=fallback;')
sub('    return value==1;','    return value;')
sub('static bool pasVersionSelected()', 'static bool pasGlinkFlag(const char *name) { return pasGlinkValue(name,0)==1; }\nstatic bool pasVersionSelected()')
sub('        uint64_t receiveDeadline', '        channel.localNode=pasGlinkValue("thor-qrtr-ap-node",ThorQrtrProbe::Broadcast);\n        uint64_t receiveDeadline')
sub('            if ((event.tx && event.cmd==ThorMssChannel::Intent)', '''            if ((event.tx && event.cmd==ThorMssChannel::Data) ||
                (!event.tx && (event.cmd==ThorMssChannel::Done || event.cmd==ThorMssChannel::DoneReuse))) {
                IOLog("THOR IPCRTR V218: frame=%u op=%s cmd=%u cid=%u value=%u chunk=%u left=%u tx_head=%u rx_tail=%u\\n",
                      i+1,event.tx?"tx":"rx",event.cmd,event.cid,event.value,event.intentCount,event.intentPackets,event.txHead,event.rxTail);
                continue;
            }
            if ((event.tx && event.cmd==ThorMssChannel::Intent)''')
sub('        if (channel.sawBlockedRequest)', '''        if (channel.one.selected && channel.localNode!=ThorQrtrProbe::Broadcast)
            IOLog("THOR QRTR V218: local=%u credit_frame=%u credit_id=%u credit_size=%u tx_end=%u done=%u\\n",
                  channel.localNode,channel.creditFrame,channel.peerIntent,channel.peerCapacity,channel.replyEnd,channel.replyDone);
        if (channel.sawBlockedRequest)''')
(root/n).write_text(t)
