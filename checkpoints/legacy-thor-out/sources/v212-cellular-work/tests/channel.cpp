#include "ThorMssChannel.h"
#include "mapped-port.h"
namespace Ch=ThorMssChannel;
struct TestPort: MappedPort {
    bool ready=true, time=true;
    unsigned snaps=0, changeAt=0, unstableAt=0, stopAt=0, nameAt=0;
    int snapshot(QcomMssGlinkSample &r) {
        const int ret=MappedPort::snapshot(r);
        if (++snaps==changeAt) r.rx_offset+=32;
        if (snaps==unstableAt) return QcomSmemUnstable;
        if (snaps==stopAt) ready=false;
        if (snaps==nameAt) write(r.rx_offset+r.cursor[2]+8,0x41414141);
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
    assert(mislen.tick()==R::Blocked && !mislen.s.count);
    Trial other;other.remote(2,37,7,0x31323334);assert(other.tick()==R::Blocked && !other.s.count);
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
    printf("PASS %u bidirectional OPEN/CLOSE order/ID cases; no-version, stale/foreign/double ACK, late drain, early close, unknown, name/ring mutation, wrap, lost READY, exact AP writes; real 2MiB SMEM parser + ASan/UBSan\n",paths);
}
