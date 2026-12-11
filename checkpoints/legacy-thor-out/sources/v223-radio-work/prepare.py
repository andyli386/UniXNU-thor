from pathlib import Path
p=Path(__file__).resolve().parent
base=p.parent/'v222-unified'
rel=Path('device/drivers/PongPower')
def replace(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
f='ThorMssChannel.h'
s=(base/rel/f).read_text()
s=replace(s,'constexpr unsigned MaxServicePackets=3;', '''constexpr unsigned MaxServicePackets=3, PostReplyPackets=8;
constexpr unsigned ServiceSlots=MaxServicePackets+PostReplyPackets;''')
s=replace(s,'constexpr unsigned MaxRecords=ServiceRecords+2; // One QMI request and one peer completion.', '''constexpr unsigned QueryRecords=ServiceRecords+2; // One QMI request and one peer completion.
constexpr unsigned MaxRecords=QueryRecords+PostReplyPackets*(4+ThorQrtrProbe::MaxFragments);''')
s=s.replace('services[MaxServicePackets]', 'services[ServiceSlots]').replace('grantTail[MaxServicePackets]', 'grantTail[ServiceSlots]')
s=replace(s,'bool serviceWindow{};', 'bool serviceWindow{}, postReplySelected{};')
s=replace(s,'''        for (auto &slot : s.services) {
            if (!current->peerServer(s.localNode,one.word(8))) break;
            current=&slot;
            ++localIntent;
        }''','''        const unsigned response=s.postReplySelected ? s.fields.responseIntent : 0;
        const unsigned last=response ? response+PostReplyPackets :
                            ThorQrtrProbe::FollowupIntent+MaxServicePackets;
        // A verified QMI data response is a valid predecessor for the next
        // control buffer. Unrelated data still terminates this directory pass.
        for (auto &slot : s.services) {
            if (localIntent>=last || (localIntent!=response && !current->peerServer(s.localNode,one.word(8)))) break;
            current=&slot;
            ++localIntent;
        }''')
s=replace(s,'''    if (s.count+unsigned(consume && !merge)+unsigned(tx!=0)>(query.enabled ? MaxRecords : s.serviceWindow ? ServiceRecords : BaseRecords)) return Result::Invalid;''','''    const unsigned limit=s.postReplySelected && query.responseIntent ? MaxRecords :
                         query.enabled ? QueryRecords : s.serviceWindow ? ServiceRecords : BaseRecords;
    if (s.count+unsigned(consume && !merge)+unsigned(tx!=0)>limit) return Result::Invalid;''')
(p/rel/f).write_text(s)
f='ThorMssVersionKernel.inc';s=(base/rel/f).read_text()
s=replace(s,'''    ThorMssChannel::Session channel{};''','''    // Only the successful cold, one-shot VERSION owner may publish this
    // pointer. Keep directory payloads and their wire receipts off its stack.
    ThorMssChannel::Session *ownedChannel{};''')
s=replace(s,'''        if (!begin(channel,session,final)) return;''','''        static ThorMssChannel::Session channel{};
        if (!begin(channel,session,final)) return;
        ownedChannel=&channel;''')
s=replace(s,'''        clock_interval_to_deadline(channel.fields.enabled ? 600''','''        channel.postReplySelected=channel.fields.enabled;
        bool postReplyWindow=false;
        clock_interval_to_deadline(channel.fields.enabled ? 600''')
s=replace(s,'''polls<(channel.fields.enabled ? 512u : 128u)''','''polls<(postReplyWindow ? 1024u : channel.fields.enabled ? 512u : 128u)''')
s=replace(s,'''            if (result!=Result::Waiting) {channelResult=result;break;}
            IOSleep(2);''','''            if (result!=Result::Waiting) {channelResult=result;break;}
            if (channel.postReplySelected && !postReplyWindow && channel.fields.responseIntent && !channel.one.stop) {
                postReplyWindow=true;
                clock_interval_to_deadline(1200,NSEC_PER_MSEC,&receiveDeadline);
                clock_interval_to_deadline(1350,NSEC_PER_MSEC,&port.deadline);
            }
            IOSleep(2);''')
s=replace(s,'''        if (!channelRequested) return;
        using Result''','''        if (!channelRequested) return;
        if (!ownedChannel) {
            IOLog("THOR IPCRTR V212: final=version-unconfirmed established=0 rcid=0 local_ack=0 remote_close=0 close_ack=0 blocked_cmd=65535 tx_head=0 tx_tail=0 rx_tail=0 rx_head=0\\n");
            return;
        }
        const auto &channel=*ownedChannel;
        using Result''')
s=replace(s,'i<ThorMssChannel::MaxServicePackets','i<ThorMssChannel::ServiceSlots')
mark='        if (channel.sawBlockedRequest)'
s=replace(s,mark,'''        if (channel.postReplySelected) {
            const unsigned response=channel.fields.responseIntent;
            unsigned grants=0,announcements=0;
            for (unsigned i=0;response && i<ThorMssChannel::ServiceSlots;++i) {
                const auto &slot=channel.services[i];
                const unsigned id=ThorQrtrProbe::FollowupIntent+1+i;
                if (id>response && slot.size) {
                    ++grants;
                    if (slot.peerServer(channel.localNode,channel.one.word(8))) ++announcements;
                }
            }
            IOLog("THOR QRTR V223: response=%u grants=%u announcements=%u\\n",response,grants,announcements);
        }
'''+mark)
(p/rel/f).write_text(s)
