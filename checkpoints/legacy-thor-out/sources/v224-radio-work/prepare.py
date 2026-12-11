from pathlib import Path
p=Path(__file__).resolve().parent
base=p.parent/'v223-unified';d=Path('device/drivers/PongPower')
def load(f):return (base/d/f).read_text()
def save(f,s):(p/d/f).write_text(s)
def e(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
f='ThorSsctlFields.h';s=load(f)
s=e(s,'namespace ThorSsctlFields {','''namespace ThorPdrState {
// QMI SERVREG v1 QUERY_STATE; 0xb4 is the modem root process-domain instance.
constexpr unsigned Service=0x42, Instance=0xb401, Message=0x21, Transaction=2;
constexpr char Domain[]="msm/modem/root_pd";
constexpr unsigned NameBytes=sizeof(Domain)-1, BodyBytes=7+3+NameBytes;
constexpr unsigned PacketBytes=32+((BodyBytes+3)&~3u), FrameBytes=16+((PacketBytes+7)&~7u);
inline bool validState(unsigned value) {
    return value==0x0fffffffu || value==0x1fffffffu || value==0x2fffffffu || value==0x7fffffffu;
}
template<class Port> void writeRequest(Port &p,uint32_t at,uint32_t local,uint32_t peer,uint32_t port) {
    uint32_t words[(FrameBytes-8)/4]={PacketBytes,0,1,1,local,0x4000,0,BodyBytes,peer,port};
    // Emit only a single QMI string TLV; no trailing NUL or adjacent memory.
    const unsigned char prefix[]={0,Transaction,0,Message,0,3+NameBytes,0,1,NameBytes,0};
    for (unsigned i=0;i<BodyBytes;++i) {
        const unsigned byte=i<sizeof(prefix)?prefix[i]:(unsigned char)Domain[i-sizeof(prefix)];
        words[10+i/4]|=uint32_t(byte)<<(8*(i%4));
    }
    for (unsigned i=0;i<sizeof(words)/sizeof(words[0]);++i) p.write(at+8+i*4,words[i]);
}
}
namespace ThorSsctlFields {''')
s=e(s,'    bool enabled{};', '    bool enabled{}, pdState{}, stateValid{};\n    uint32_t state{};')
s=e(s,'    if (data[0]!=2 || le16(data+1)!=Transaction || le16(data+3)!=Message ||', '''    const unsigned transaction=q.pdState ? ThorPdrState::Transaction : Transaction;
    const unsigned message=q.pdState ? ThorPdrState::Message : Message;
    if (data[0]!=2 || le16(data+1)!=transaction || le16(data+3)!=message ||''')
s=e(s,'    bool found=false;', '    bool found=false,haveState=false;\n    uint32_t state=0;')
s=e(s,'        ++count;', '''        if (q.pdState && type==0x10) {
            if (haveState || len!=4) return false;
            state=uint32_t(le16(data+at))|(uint32_t(le16(data+at+2))<<16);
            if (!ThorPdrState::validState(state)) return false;
            haveState=true;
        }
        ++count;''')
s=e(s,'    if (!found) return false;', '''    if (!found || (result && haveState)) return false;
    q.stateValid=haveState;q.state=state;''')
save(f,s)
f='ThorMssChannel.h';s=load(f)
s=e(s,'    const bool canQuery=query.enabled', '''    const auto requestBytes=query.pdState ? ThorPdrState::PacketBytes : ThorSsctlFields::PacketBytes;
    const bool matchingServer=server && (query.pdState ?
        server->peerServer(s.localNode,one.word(8)) && server->word(36)==ThorPdrState::Service &&
            server->word(40)==ThorPdrState::Instance :
        ThorSsctlFields::endpoint(*server,s.localNode,one.word(8)));
    const bool canQuery=query.enabled''')
s=e(s,'s.replyDone==DoneReuse && s.peerCapacity>=ThorSsctlFields::PacketBytes &&\n                        ThorSsctlFields::endpoint(*server,s.localNode,one.word(8))','s.replyDone==DoneReuse && s.peerCapacity>=requestBytes && matchingServer')
s=e(s,'(sendQuery ? 64u : 72u)', '(sendQuery ? 16u+((requestBytes+7u)&~7u) : 72u)')
s=e(s,'            ThorSsctlFields::writeRequest(p,at,s.localNode,server->word(44),server->word(48));','''            if (query.pdState)
                ThorPdrState::writeRequest(p,at,s.localNode,server->word(44),server->word(48));
            else ThorSsctlFields::writeRequest(p,at,s.localNode,server->word(44),server->word(48));''')
s=e(s,'event.qmi=true;event.intentCount=ThorSsctlFields::PacketBytes;', 'event.qmi=true;event.intentCount=requestBytes;')
save(f,s)
f='ThorMssVersionKernel.inc';s=load(f)
s=e(s,'        channel.postReplySelected=channel.fields.enabled;', '''        channel.fields.pdState=channel.serviceWindow && pasGlinkFlag("thor-qrtr-pd-state");
        channel.fields.enabled|=channel.fields.pdState;
        channel.postReplySelected=channel.fields.enabled;''')
s=e(s,'            IOLog("THOR QMI V222: selected=1', '''            if (q.pdState)
                IOLog("THOR QMI V224: source_intent=%u peer_node=%u peer_port=%u local_port=16384 txn=2 msg=33 tx_end=%u send_tail=%u done=%u response_intent=%u body=%u tlvs=%u result=%u error=%u state_valid=%u state=%u\\n",
                      q.sourceIntent,q.peerNode,q.peerPort,q.end,q.sendTail,q.done,q.responseIntent,q.bodyLength,q.tlvCount,q.result,q.error,unsigned(q.stateValid),q.state);
            else IOLog("THOR QMI V222: selected=1''')
save(f,s)
