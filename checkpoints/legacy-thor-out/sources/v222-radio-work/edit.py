from pathlib import Path
p=Path(__file__).parent/'device/drivers/PongPower'
base=Path(__file__).resolve().parent.parent/'v221-unified/device/drivers/PongPower'
for n in ['ThorMssChannel.h','ThorQrtrProbe.h','ThorMssVersionKernel.inc']:(p/n).write_bytes((base/n).read_bytes())
def rep(n,a,b):
 f=p/n;s=f.read_text();assert s.count(a)==1,a;f.write_text(s.replace(a,b))
f='ThorQrtrProbe.h'
rep(f,'uint8_t bytes[Capacity]{};','uint8_t bytes[160]{}; // SSCTL response allowance; control-only grants remain capped at 64.')
f='ThorMssChannel.h'
rep(f,'#include "ThorQrtrProbe.h"','#include "ThorQrtrProbe.h"\n#include "ThorSsctlFields.h"')
rep(f,'constexpr unsigned MaxRecords=BaseRecords+MaxServicePackets*(4+ThorQrtrProbe::MaxFragments);','constexpr unsigned ServiceRecords=BaseRecords+MaxServicePackets*(4+ThorQrtrProbe::MaxFragments);\nconstexpr unsigned MaxRecords=ServiceRecords+2; // One QMI request and one peer completion.')
rep(f,'    bool followup{};','    bool followup{}, qmi{};')
rep(f,'    bool serviceWindow{};','    bool serviceWindow{};\n    ThorSsctlFields::Query fields{};')
rep(f,'payload=8+(n<=ThorQrtrProbe::Capacity ?','payload=8+(n<=(s.fields.end && !s.fields.responseIntent ? ThorSsctlFields::ResponseCapacity : ThorQrtrProbe::Capacity) ?')
rep(f,'    const bool listen=one.selected && !one.stop && (!receiver.completed || replyWindow) &&','''    const auto *server=localIntent==3 ? &s.followup :
                       localIntent>3 ? &s.services[localIntent-4] : nullptr;
    auto &query=s.fields;
    const bool pendingDone=query.end && !query.done;
    const bool canQuery=query.enabled && !query.end && server && !receiver.size &&
                        s.replyDone==DoneReuse && s.peerCapacity>=ThorSsctlFields::PacketBytes &&
                        ThorSsctlFields::endpoint(*server,s.localNode,one.word(8));
    const bool listen=one.selected && !one.stop && (!receiver.completed || replyWindow || pendingDone) &&''')
rep(f,'    if (receiver.grantPending) {\n        tx=', '    bool sendQuery=false, finishQuery=false;\n    if (receiver.grantPending) {\n        tx=')
rep(f,'    } else if (r.cursor[2]!=r.cursor[3]) {','''    } else if (listen && canQuery && r.cursor[2]==r.cursor[3] && tail==s.txHead) {
        sendQuery=true;tx=Data;cid=LocalId;
    } else if (r.cursor[2]!=r.cursor[3]) {''')
rep(f,'''            if (!s.replyEnd || s.replyDone || id!=s.remoteId || packet.param!=s.peerIntent || s.remoteClose) {''','''            finishQuery=pendingDone && s.replyDone==DoneReuse;
            if (!s.replyEnd || (s.replyDone && !finishQuery) || id!=s.remoteId || packet.param!=s.peerIntent || s.remoteClose) {''')
rep(f,'            if (tail<s.replyEnd) return Result::Waiting;', '            if (tail<(finishQuery?query.end:s.replyEnd)) return Result::Waiting;')
rep(f,'packet.param<=ThorQrtrProbe::Capacity) {','packet.param<=(query.end && !query.responseIntent ? ThorSsctlFields::ResponseCapacity : ThorQrtrProbe::Capacity)) {')
rep(f,'const uint32_t txBytes=tx==Data ? 72 :', 'const uint32_t txBytes=tx==Data ? (sendQuery ? 64u : 72u) :')
rep(f,'(s.serviceWindow ? MaxRecords : BaseRecords)', '(query.enabled ? MaxRecords : s.serviceWindow ? ServiceRecords : BaseRecords)')
rep(f,'            event.followup=next &&','            event.qmi=finishQuery;\n            event.followup=next &&')
rep(f,'                receiver.completed=!receiver.remaining;', '''                receiver.completed=!receiver.remaining;
                if (serviceSlot && receiver.completed)
                    ThorSsctlFields::match(query,receiver,localIntent,s.localNode);''')
rep(f,'        case Done: case DoneReuse:s.replyDone=packet.cmd();break;','''        case Done: case DoneReuse:
            if (finishQuery) query.done=packet.cmd();
            else s.replyDone=packet.cmd();
            break;''')
rep(f,'        if (tx==Data) {\n            // GLINK','''        if (sendQuery) {
            ThorSsctlFields::writeRequest(p,at,s.localNode,server->word(44),server->word(48));
        } else if (tx==Data) {
            // GLINK''')
rep(f,'            event.value=param; event.intentCount=ThorQrtrProbe::HelloBytes;\n            s.replyEnd=s.txHead;','''            event.value=param;
            if (sendQuery) {
                event.qmi=true;event.intentCount=ThorSsctlFields::PacketBytes;
                query.sourceIntent=localIntent-1;query.peerNode=server->word(44);
                query.peerPort=server->word(48);query.sendTail=tail;query.end=s.txHead;
            } else {event.intentCount=ThorQrtrProbe::HelloBytes;s.replyEnd=s.txHead;}''')
f='ThorMssVersionKernel.inc'
rep(f,'        clock_interval_to_deadline(250,NSEC_PER_MSEC,&port.deadline);\n        channel.one.selected','        channel.one.selected')
rep(f,'''        clock_interval_to_deadline(150,NSEC_PER_MSEC,&receiveDeadline);
        channelResult=Result::Timeout;
        for (unsigned polls=0; polls<128 && port.inTime(); ++polls) {''','''        channel.fields.enabled=channel.serviceWindow && pasGlinkFlag("thor-qrtr-ssctl-fields");
        clock_interval_to_deadline(channel.fields.enabled ? 600 : 150,NSEC_PER_MSEC,&receiveDeadline);
        clock_interval_to_deadline(channel.fields.enabled ? 750 : 250,NSEC_PER_MSEC,&port.deadline);
        channelResult=Result::Timeout;
        for (unsigned polls=0; polls<(channel.fields.enabled ? 512u : 128u) && port.inTime(); ++polls) {''')
rep(f,'''            if (event.serviceIntent) {''','''            if (event.qmi) {
                IOLog("THOR IPCRTR V222: frame=%u op=%s cmd=%u cid=%u value=%u chunk=%u left=%u tx_head=%u rx_tail=%u\\n",
                      i+1,event.tx?"tx":"rx",event.cmd,event.cid,event.value,event.intentCount,event.intentPackets,
                      event.txHead,event.rxTail);
                continue;
            }
            if (event.serviceIntent) {''')
rep(f,'        if (channel.sawBlockedRequest)', '''        if (channel.fields.enabled) {
            const auto &q=channel.fields;
            IOLog("THOR QMI V222: selected=1 source_intent=%u peer_node=%u peer_port=%u local_port=16384 txn=1 msg=31 queried=34 tx_end=%u send_tail=%u done=%u response_intent=%u body=%u tlvs=%u result=%u error=%u\\n",
                  q.sourceIntent,q.peerNode,q.peerPort,q.end,q.sendTail,q.done,q.responseIntent,q.bodyLength,q.tlvCount,q.result,q.error);
        }
        if (channel.sawBlockedRequest)''')
f='ThorMssChannel.h'
rep(f,'    bool sendQuery=false, finishQuery=false;', '''    bool sendQuery=false, finishQuery=false;
    // A peer can pipeline its next service allocation behind the SSCTL record.
    // Retain that request in the FIFO and service it on the next step.
    bool pendingRequest=false;
    if (listen && canQuery && r.cursor[2]!=r.cursor[3]) {
        packet=peek(p,r,s);
        pendingRequest=packet.length==8 && packet.cmd()==IntentReq && packet.cid()==s.remoteId &&
                       packet.param>0 && packet.param<=ThorSsctlFields::ResponseCapacity;
        if (pendingRequest && tail<s.txHead) return Result::Waiting;
    }''')
rep(f,'canQuery && r.cursor[2]==r.cursor[3] && tail==s.txHead','canQuery && (r.cursor[2]==r.cursor[3] || pendingRequest) && tail==s.txHead')
rep(f,'if ((consume || blockedOpen || blockedIntent || blockedRequest) && !samePacket','if ((consume || blockedOpen || blockedIntent || blockedRequest || pendingRequest) && !samePacket')
