#include <string.h>
#include "ThorMssChannel.h"
#include "mapped-port.h"
namespace Ch=ThorMssChannel;
struct TestPort: MappedPort {
    bool ready=true, time=true;
    unsigned snaps=0, changeAt=0, unstableAt=0, stopAt=0, nameAt=0, paramAt=0;
    int snapshot(QcomMssGlinkSample &r) {
        const int ret=MappedPort::snapshot(r);
        if (++snaps==changeAt) r.rx_offset+=32;
        if (snaps==unstableAt) return QcomSmemUnstable;
        if (snaps==stopAt) ready=false;
        if (snaps==nameAt) write(r.rx_offset+r.cursor[2]+8,0x41414141);
        if (snaps==paramAt) write(r.rx_offset+r.cursor[2]+4,1048576);
        return ret;
    }
    bool live(){return ready;} bool inTime(){return time;}
};
struct Trial {
    TestPort p; ThorMssVersion::Session v; Ch::Session s;
    uint32_t desc,tx,rx;
    Trial(bool agree=true) {
        desc=p.append(478,32);tx=p.append(479,16384);
        assert(!p.snapshot(v.cold) && ThorMssVersion::coldOk(v.cold));
        const uint32_t realRx=0xe31d8, next=P+p.read(P+12);p.append(17,realRx-next-32);
        rx=p.append(480,16384);assert(rx==realRx);
        remote(0,1,7);
        assert(ThorMssVersion::step(v,p)==ThorMssVersion::State::Wait);
        assert(ThorMssVersion::step(v,p)==ThorMssVersion::State::Wait);
        if(!agree)return;
        drain();remote(1,1,0);
        assert(ThorMssVersion::step(v,p)==ThorMssVersion::State::Wait);
        auto result=ThorMssVersion::step(v,p);
        assert(result==ThorMssVersion::State::Agreed && Ch::begin(s,v,result));
    }
    void drain(){p.write(desc,p.read(desc+4));}
    void remote(unsigned cmd,unsigned id,unsigned param=0,unsigned lo=0x52435049,unsigned hi=0xab005254) {
        const auto pos=p.read(desc+12);
        p.write(rx+pos,(id<<16)|cmd);p.write(rx+pos+4,param);
        const auto n=(cmd==Ch::Open && (param&0xffffu)==7)?16u:8u;
        if(n==16){p.write(rx+pos+8,lo);p.write(rx+pos+12,hi);}
        p.write(desc+12,pos+n);
    }
    void named(unsigned cid,const char *name,unsigned prio=0) {
        uint32_t pos=p.read(desc+12);
        unsigned n=unsigned(strlen(name))+1, rounded=(n+7)&~7u;
        p.write(rx+pos,(cid<<16)|2);p.write(rx+pos+4,(prio<<16)|n);
        for (unsigned i=0;i<rounded;i+=4) {
            uint32_t w=0;
            for(unsigned j=0;j<4 && i+j<n;j++) w|=uint32_t(uint8_t(name[i+j]))<<(j*8);
            p.write(rx+pos+8+i,w);
        }
        p.write(desc+12,pos+8+rounded);
    }
    void intents(unsigned cid,unsigned n,unsigned first=0) {
        uint32_t pos=p.read(desc+12);
        p.write(rx+pos,(cid<<16)|Ch::Intent);p.write(rx+pos+4,n);
        for(unsigned i=0;i<n;i++) {p.write(rx+pos+8+8*i,1024u+i);p.write(rx+pos+12+8*i,first+i);}
        p.write(desc+12,pos+8+8*n);
    }
    void closing(){localOpen();peerOpen(2);peerAck();closeRequest();drain();}
    Ch::Result tick(){return Ch::step(s,v,p);}
    void wait(){assert(tick()==Ch::Result::Waiting);}
    void localOpen(){
        const auto old=s.txHead;
        wait();
        assert(s.openEnd==old+16 && p.read(tx+old)==0x10002 && p.read(tx+old+4)==7);
        assert(p.read(tx+old+8)==0x52435049 && p.read(tx+old+12)==0x5254);
    }
    void peerOpen(unsigned id=37){remote(Ch::Open,id,7);wait();assert(s.remoteId==id && p.read(tx+s.txHead-8)==((id<<16)|Ch::OpenAck));}
    void peerAck(){remote(Ch::OpenAck,Ch::LocalId);drain();wait();assert(s.localAck);}
    void closeRequest(){drain();wait();assert(s.established && s.closeEnd && p.read(tx+s.txHead-8)==0x10003);}
};
int main(){
    using R=Ch::Result;
    // Both initiators, both orders of the peer's replies and close packets,
    // including independent TX drain. Remote ID 1 is legal in its own space.
    unsigned paths=0;
    for(bool peerFirst:{false,true})for(bool ackFirst:{false,true})for(bool closeAckFirst:{false,true})for(unsigned id:{0u,1u,37u,65535u}){
        Trial t;
        if(peerFirst)t.peerOpen(id);
        t.localOpen();
        if(!peerFirst && !ackFirst)t.peerOpen(id);
        t.peerAck();
        if(!peerFirst && ackFirst)t.peerOpen(id);
        t.closeRequest();t.drain();
        if(closeAckFirst){t.remote(11,1);t.wait();assert(t.s.localCloseAck);}
        t.remote(3,id);t.wait();assert(t.s.remoteClose && t.p.read(t.tx+t.s.txHead-8)==((id<<16)|11u));
        if(!closeAckFirst) {t.remote(11,1);t.wait();}
        t.wait();t.drain();assert(t.tick()==R::Closed && t.s.count==8);++paths;
    }
    Trial ng(false);assert(!Ch::begin(ng.s,ng.v,ThorMssVersion::State::Agreed));
    assert(ng.tick()==R::NoVersion);
    Trial pre; pre.remote(4,1);assert(pre.tick()==R::Invalid && !pre.s.count);
    Trial wrong;wrong.localOpen();wrong.remote(4,2);wrong.drain();assert(wrong.tick()==R::Invalid && wrong.s.rxTail==16);
    Trial stale;stale.localOpen();stale.remote(4,1);stale.wait();assert(!stale.s.localAck && stale.s.rxTail==16);
    stale.drain();stale.wait();assert(stale.s.localAck);
    Trial dupe;dupe.peerOpen();dupe.remote(2,37,7);assert(dupe.tick()==R::Invalid);
    Trial noPeer;noPeer.remote(3,0);assert(noPeer.tick()==R::Invalid && !noPeer.s.count);
    Trial priority;priority.remote(2,0,0xcafe0007,0x52435049,0xfe005254);
    QcomMssGlinkSample observed{};
    assert(!priority.p.snapshot(observed) && observed.ipcrtr_open_request && observed.remote_cid==0);
    priority.wait();assert(priority.s.ackEnd && !priority.s.remoteId);
    assert(priority.p.read(priority.tx+priority.s.ackEnd-8)==4);
    Trial mislen;mislen.remote(2,0,0xcafe0008);
    assert(!mislen.p.snapshot(observed) && !observed.ipcrtr_open_request);
    assert(mislen.tick()==R::Waiting && !mislen.s.count);
    Trial other;other.remote(2,37,7,0x31323334);other.wait();assert(other.s.count==2 && other.s.heldCount==1 && other.s.openEnd==32 && !other.s.ackEnd);
    Trial badName;badName.remote(2,37,7,0x52435049,0xffff5254);assert(badName.tick()==R::Blocked && badName.s.rxTail==16);
    Trial wrongSize;wrongSize.remote(2,37,0xffffffff);assert(wrongSize.tick()==R::Blocked && !wrongSize.s.count);
    Trial unk;unk.remote(9,5,1024);assert(unk.tick()==R::Blocked && unk.s.blockedCmd==9 && !unk.s.count);
    Trial early;early.peerOpen();early.remote(3,37);early.wait();early.drain();assert(early.tick()==R::EarlyClose && !early.s.established);
    Trial crossed;crossed.localOpen();crossed.peerOpen();crossed.remote(3,37);crossed.wait();crossed.wait();crossed.drain();crossed.remote(11,1);crossed.wait();assert(crossed.tick()==R::EarlyClose && !crossed.s.established);
    Trial split;split.remote(2,37,0x80000007);split.p.write(split.desc+12,24);
    assert(!split.p.snapshot(observed) && !observed.ipcrtr_open_request);
    split.wait();assert(split.s.rxTail==16 && !split.s.count);
    split.p.write(split.desc+12,32);split.wait();assert(split.s.remoteId==37);
    Trial race;race.remote(2,37,7);race.p.nameAt=race.p.snaps+2;
    assert(race.tick()==R::Epoch && !race.s.count && race.s.rxTail==16);
    Trial lost;lost.p.stopAt=lost.p.snaps+2;assert(lost.tick()==R::Epoch && !lost.s.count);
    Trial moved;moved.p.changeAt=moved.p.snaps+2;assert(moved.tick()==R::Epoch && !moved.s.count);
    Trial res;res.p.unstableAt=res.p.snaps+2;res.wait();assert(!res.s.count);res.localOpen();
    Trial timeout;timeout.p.time=false;assert(timeout.tick()==R::Timeout && !timeout.s.count);
    Trial external;external.p.write(external.desc+4,24);assert(external.tick()==R::Epoch && !external.s.count);
    Trial wrap;wrap.p.write(wrap.desc+12,0);assert(wrap.tick()==R::Epoch && !wrap.s.count);
    Trial aux;aux.localOpen();aux.drain();aux.remote(Ch::OpenAck,1,0x80000000);aux.wait();assert(aux.s.localAck);
    aux.peerOpen(0);aux.closeRequest();aux.drain();aux.remote(Ch::Close,0,0xabcd);aux.wait();aux.remote(Ch::CloseAck,1,7);aux.wait();aux.drain();assert(aux.tick()==R::Closed);
    Trial held;held.localOpen();held.peerAck();held.peerOpen();held.wait();assert(!held.s.established);held.closeRequest();
    held.remote(11,1);held.wait();assert(!held.s.localCloseAck);held.drain();held.wait();assert(held.s.localCloseAck);
    Trial ackdup;ackdup.localOpen();ackdup.peerAck();ackdup.remote(4,1);assert(ackdup.tick()==R::Invalid);
    Trial a;auto before=a.p.words;
    a.localOpen();
    for(size_t i=0;i<before.size();i++) if(before[i]!=a.p.words[i])
        assert(i*4==a.desc+4 || (i*4>=a.tx+16 && i*4<a.tx+32));
    // Replay the 16..64 RX geometry with fixtures, never inferred hardware names.
    Trial queued;queued.named(77,"fixture-control",0xdada);queued.remote(2,9,7);queued.remote(4,1);
    assert(queued.p.read(queued.desc+12)==64);
    queued.wait();
    assert(queued.s.rxTail==40 && queued.s.openEnd==32 && !queued.s.ackEnd && queued.s.heldCount==1);
    assert(queued.s.deferred[0].cid==77 && queued.s.deferred[0].priority==0xdada &&
           strcmp(queued.s.deferred[0].name,"fixture-control")==0 && queued.s.log[0].held==1);
    queued.wait();queued.drain();queued.wait();queued.closeRequest();queued.drain();
    queued.remote(3,9);queued.wait();queued.remote(11,1);queued.wait();queued.drain();assert(queued.tick()==R::Closed);
    assert(queued.s.count==9 && queued.s.remoteId==9 && queued.s.established);
    for (unsigned i=0;i<queued.s.count;i++) assert(!queued.s.log[i].tx || queued.s.log[i].cid!=77);
    Trial limit;for(unsigned i=0;i<4;i++){limit.named(i,"fixture");limit.wait();}
    limit.named(42,"fifth");assert(limit.tick()==R::Blocked && limit.s.rxTail==80 &&
        limit.s.sawBlockedOpen && limit.s.blockedNameLength==6 && limit.s.blockedAvailable==16);
    Trial duplicate;duplicate.named(11,"other");duplicate.wait();duplicate.named(11,"IPCRTR");
    assert(duplicate.tick()==R::Invalid && !duplicate.s.ackEnd);
    Trial clash;clash.peerOpen(7);clash.named(7,"fixture");assert(clash.tick()==R::Invalid);
    Trial bad;bad.named(4,"line break");assert(bad.tick()==R::Blocked && bad.s.sawBlockedOpen &&
        bad.s.rxTail==16 && !bad.s.openEnd && !bad.s.heldCount);
    Trial sizing;sizing.named(99,"fixture-name");sizing.p.write(sizing.desc+12,32);sizing.wait();
    assert(!sizing.s.heldCount && sizing.s.rxTail==16);sizing.p.write(sizing.desc+12,40);sizing.wait();
    assert(sizing.s.heldCount==1 && sizing.s.rxTail==40);
    Trial recheck;recheck.named(45,"fixture-name");recheck.p.nameAt=recheck.p.snaps+2;
    assert(recheck.tick()==R::Epoch && recheck.s.rxTail==16 && !recheck.s.count && !recheck.s.heldCount);
    Trial lostHeld;lostHeld.named(3,"fixture");lostHeld.p.stopAt=lostHeld.p.snaps+2;
    assert(lostHeld.tick()==R::Epoch && !lostHeld.s.heldCount && lostHeld.s.rxTail==16);
    Trial max;max.named(3,"012345678901234567890123456789012345678901234567890123456789012");max.wait();
    assert(max.s.deferred[0].length==64 && max.s.rxTail==88 && max.s.deferred[0].name[63]==0);
    Trial over;over.named(3,"0123456789012345678901234567890123456789012345678901234567890123");
    assert(over.tick()==R::Blocked && over.s.sawBlockedOpen && over.s.blockedNameLength==65 && over.s.rxTail==16);
    // Match the hardware's 72..576 available window, using constructed
    // advertisements. The capture did not record CID, count, or a raw body.
    Trial arrived;arrived.named(1,"SSM_RTR_MODEM_APPS");arrived.wait();arrived.peerOpen(2);
    arrived.peerAck();arrived.closeRequest();arrived.drain();assert(arrived.s.rxTail==72);
    for(unsigned i=0;i<30;i++) arrived.intents(2,1,i);
    arrived.intents(2,2,30);assert(arrived.p.read(arrived.desc+12)==576);
    auto beforeRetire=arrived.p.words;
    for(unsigned i=0;i<31;i++) arrived.wait();
    assert(arrived.s.rxTail==576 && arrived.s.retiredCount==32 && arrived.s.count==7);
    auto &burst=arrived.s.log[6];assert(burst.cmd==5 && !burst.tx && burst.cid==2 &&
        burst.intentCount==32 && burst.intentPackets==31 && burst.rxTail==576);
    for(size_t i=0;i<beforeRetire.size();i++) if(beforeRetire[i]!=arrived.p.words[i]) assert(i*4==arrived.desc+8);
    arrived.remote(3,2);arrived.wait();arrived.remote(11,1);arrived.wait();arrived.drain();assert(arrived.tick()==R::Closed);
    Trial foreign;foreign.closing();foreign.intents(1,1);auto oldTail=foreign.s.rxTail;
    assert(foreign.tick()==R::Blocked && foreign.s.sawBlockedIntent && foreign.s.blockedIntentCid==1 &&
        foreign.s.blockedIntentCount==1 && foreign.s.rxTail==oldTail && !foreign.s.retiredCount);
    Trial unopened;unopened.intents(2,1);assert(unopened.tick()==R::Blocked && !unopened.s.count);
    Trial part;part.closing();part.intents(2,4);oldTail=part.s.rxTail;part.p.write(part.desc+12,oldTail+16);
    part.wait();assert(part.s.rxTail==oldTail);part.p.write(part.desc+12,oldTail+40);
    part.wait();assert(part.s.rxTail==oldTail+40 && part.s.retiredCount==4);
    Trial trunc;trunc.closing();trunc.remote(5,2,0xffffffff);oldTail=trunc.s.rxTail;
    assert(trunc.tick()==R::Blocked && trunc.s.rxTail==oldTail);
    Trial zero;zero.closing();zero.intents(2,0);assert(zero.tick()==R::Blocked && !zero.s.retiredCount);
    Trial size;size.closing();size.intents(2,1);size.p.write(size.rx+size.s.rxTail+8,0);
    assert(size.tick()==R::Blocked && !size.s.retiredCount);
    Trial dup;dup.closing();dup.intents(2,2);dup.p.write(dup.rx+dup.s.rxTail+20,0);
    assert(dup.tick()==R::Blocked && !dup.s.retiredCount);
    Trial older;older.closing();older.intents(2,2,7);older.wait();oldTail=older.s.rxTail;
    older.intents(2,1,7);assert(older.tick()==R::Blocked && older.s.rxTail==oldTail && older.s.retiredCount==2);
    Trial budget;budget.closing();budget.intents(2,64);budget.wait();oldTail=budget.s.rxTail;budget.intents(2,1,64);
    assert(budget.tick()==R::Blocked && budget.s.rxTail==oldTail && budget.s.retiredCount==64);
    Trial mutation;mutation.closing();mutation.intents(2,3);mutation.p.nameAt=mutation.p.snaps+2;
    assert(mutation.tick()==R::Epoch && !mutation.s.retiredCount);
    Trial gone;gone.closing();gone.intents(2,1);gone.p.stopAt=gone.p.snaps+2;
    assert(gone.tick()==R::Epoch && !gone.s.retiredCount);
    Trial after;after.closing();after.remote(3,2);after.wait();after.intents(2,1);
    assert(after.tick()==R::Blocked && !after.s.retiredCount);
    Trial inter;inter.closing();inter.intents(2,1);inter.wait();inter.remote(11,1);inter.wait();
    inter.intents(2,2,1);inter.wait();inter.remote(3,2);inter.wait();inter.drain();assert(inter.tick()==R::Closed);
    // Only the first of the last three commands (7) was visible on v214.
    // The CID, size and both closing controls here are synthetic.
    Trial req;req.named(1,"SSM_RTR_MODEM_APPS");req.wait();req.peerOpen(2);req.peerAck();req.closeRequest();
    for (unsigned i=0;i<30;i++) req.intents(2,1,i);
    for (unsigned i=0;i<30;i++) req.wait();
    assert(req.s.rxTail==552 && req.s.txHead==48);
    req.remote(7,2,4321);req.remote(11,1);req.remote(3,2);assert(req.p.read(req.desc+12)==576);
    req.wait();assert(req.s.rxTail==552 && !req.s.refusals); // CLOSE not drained yet.
    req.drain();
    const auto beforeAck=req.p.words;
    req.wait();assert(req.s.rxTail==560 && req.s.txHead==56 && req.s.refusals==1);
    assert(req.p.read(req.tx+48)==0x10008 && !req.p.read(req.tx+52));
    for (size_t i=0;i<beforeAck.size();i++) if (beforeAck[i]!=req.p.words[i])
        assert(i*4==req.desc+8 || i*4==req.desc+4 || i*4==req.tx+48 || i*4==req.tx+52);
    assert(req.s.log[7].cmd==7 && req.s.log[7].value==4321 && !req.s.log[7].tx);
    assert(req.s.log[8].cmd==8 && !req.s.log[8].value && req.s.log[8].tx);
    req.wait();req.wait();req.wait();req.drain();assert(req.tick()==R::Closed && req.s.rxTail==576);
    Trial cap;cap.closing();for (unsigned i=0;i<Ch::MaxRefusals;i++){cap.remote(7,2,0xffffffff);cap.wait();}
    cap.remote(7,2,1);oldTail=cap.s.rxTail;assert(cap.tick()==R::Blocked && cap.s.rxTail==oldTail && cap.s.sawBlockedRequest);
    Trial late;late.closing();late.remote(11,1);late.wait();late.remote(7,2,64);
    assert(late.tick()==R::Blocked && !late.s.refusals);
    Trial beyond;beyond.closing();beyond.remote(3,2);beyond.wait();beyond.remote(7,2,64);
    assert(beyond.tick()==R::Blocked && !beyond.s.refusals);
    Trial otherReq;otherReq.closing();otherReq.remote(7,1,77);oldTail=otherReq.s.rxTail;
    assert(otherReq.tick()==R::Blocked && otherReq.s.sawBlockedRequest && otherReq.s.blockedRequestCid==1 &&
           otherReq.s.blockedRequestSize==77 && otherReq.s.blockedRequestAvail==8 && otherReq.s.rxTail==oldTail);
    Trial noSize;noSize.closing();noSize.remote(7,2,0);assert(noSize.tick()==R::Blocked && !noSize.s.refusals);
    Trial preOpen;preOpen.remote(7,2,32);assert(preOpen.tick()==R::Blocked && !preOpen.s.count);
    Trial reqChanged;reqChanged.closing();reqChanged.remote(7,2,123);reqChanged.p.paramAt=reqChanged.p.snaps+2;
    assert(reqChanged.tick()==R::Epoch && !reqChanged.s.refusals);
    Trial reqStopped;reqStopped.closing();reqStopped.remote(7,2,123);reqStopped.p.stopAt=reqStopped.p.snaps+2;
    assert(reqStopped.tick()==R::Epoch && !reqStopped.s.refusals);
    printf("PASS v215 INTENT_REQ remote/local CID, zero grant, TX-drained CLOSE, exact writes, cursor 552/576, close ordering, wrong-phase/CID/size/budget and epoch loss\n");
    printf("PASS closing-channel INTENT retirement, exact RX-only mutation, 504-byte backlog, segmentation, foreign phase/CID, duplicate, bounds, snapshot races, budget and interleaving\n");
    printf("PASS bounded deferred OPEN, no foreign ACK, complete close, name/cid/capacity/partial/mutation/loss tests\n");
    printf("PASS %u bidirectional OPEN/CLOSE order/ID cases; no-version, stale/foreign/double ACK, late drain, early close, unknown, name/ring mutation, wrap, lost READY, exact AP writes; real 2MiB SMEM parser + ASan/UBSan\n",paths);
}
