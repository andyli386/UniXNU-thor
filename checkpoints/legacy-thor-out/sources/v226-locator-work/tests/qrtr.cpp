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
auto start=[](Trial &t) {
    t.s.one.selected=true;t.localOpen();t.peerOpen(2);t.peerAck();t.drain();t.wait();
    assert(t.s.established && !t.s.closeEnd);
};
auto grant=[&](Trial &t,unsigned n=52) {
    t.remote(Ch::IntentReq,2,n);
    const auto before=t.s.txHead;t.wait();
    assert(t.s.one.size==n && t.s.one.grantPending && t.s.txHead==before+16);
    assert(t.p.read(t.tx+before)==0x10005 && t.p.read(t.tx+before+4)==1 &&
           t.p.read(t.tx+before+8)==n && t.p.read(t.tx+before+12)==1);
    t.wait();assert(t.s.one.grantEnd==before+24 && t.p.read(t.tx+before+16)==0x10008 && t.p.read(t.tx+before+20)==1);
};
uint8_t data[160]{};
auto setword=[&](unsigned off,uint32_t x){for(unsigned j=0;j<4;j++)data[off+j]=uint8_t(x>>(j*8));};
setword(0,1);setword(4,2);setword(20,20);setword(28,0xfffffffe);setword(32,2);
auto piece=[&](Trial &t,unsigned cmd,unsigned off,unsigned n,unsigned left,unsigned id=2,unsigned iid=1){
    const auto pos=t.p.read(t.desc+12);
    t.p.write(t.rx+pos,(id<<16)|cmd);t.p.write(t.rx+pos+4,iid);
    t.p.write(t.rx+pos+8,n);t.p.write(t.rx+pos+12,left);
    for(unsigned i=0;i<((n+7)&~7u);i+=4) {
        uint32_t w=0;for(unsigned j=0;j<4;j++)if(i+j<n)w|=uint32_t(data[off+i+j])<<(8*j);
        t.p.write(t.rx+pos+16+i,w);
    }
    t.p.write(t.desc+12,pos+16+((n+7)&~7u));
};
for(bool split:{false,true}) {
 Trial t;start(t);t.intents(2,30,1);t.wait();assert(t.s.retiredCount==30 && !t.s.closeEnd);
 grant(t);
 const auto head=t.s.txHead;
 if(split) {
    piece(t,9,0,11,41);t.wait();assert(!t.s.one.used);t.drain();t.wait();
    assert(t.s.one.used==11 && !t.s.one.completed && t.s.txHead==head);
    piece(t,12,11,7,34);t.wait();piece(t,12,18,34,0);
 } else { t.drain();piece(t,9,0,52,0); }
 t.wait();
 assert(t.s.one.completed && t.s.one.used==52 && t.s.one.control()==2);
 assert(t.p.read(t.tx+head)==0x10006 && t.p.read(t.tx+head+4)==1 && t.s.txHead==head+8);
 auto q=t.s.one;q.bytes[32]=3;assert(!q.control());q=t.s.one;q.bytes[20]=24;assert(!q.control());
 q=t.s.one;q.bytes[28]=11;assert(!q.control());q=t.s.one;q.bytes[0]=3;assert(!q.control());
 assert(!t.s.closeEnd);t.wait();t.drain();
 t.remote(11,1);t.wait();t.remote(3,2);t.wait();t.drain();assert(t.tick()==R::Closed);
}
for(unsigned bad=0;bad<5;bad++) {
 Trial t;start(t);grant(t);t.drain();
 piece(t,bad==0?12:9,0,bad==1?53:30,bad==2?30:0,bad==3?9:2,bad==4?4:1);
 auto tail=t.s.rxTail;assert(t.tick()==R::Blocked && t.s.rxTail==tail && !t.s.one.completed);
}
Trial partial;start(partial);grant(partial);partial.drain();piece(partial,9,0,52,0);
auto end=partial.p.read(partial.desc+12);partial.p.write(partial.desc+12,end-8);partial.wait();
assert(!partial.s.one.used);partial.p.write(partial.desc+12,end);partial.wait();assert(partial.s.one.completed);
Trial disabled;disabled.closing();disabled.remote(9,2,1);assert(disabled.tick()==R::Blocked);
Trial over;start(over);over.remote(7,2,65);over.wait();over.wait();assert(over.s.closeEnd && !over.s.one.size);
over.drain();over.wait();assert(over.s.refusals==1);
Trial timer;start(timer);timer.s.one.stop=true;timer.wait();assert(timer.s.closeEnd);
Trial inc;start(inc);grant(inc);inc.drain();piece(inc,9,0,1,51);inc.wait();piece(inc,12,1,3,47);
assert(inc.tick()==R::Blocked && inc.s.one.used==1);
Trial race;start(race);grant(race);race.drain();piece(race,9,0,52,0);
race.p.nameAt=race.p.snaps+2;assert(race.tick()==R::Epoch && !race.s.one.used);
printf("PASS single nonreusable GLINK credit, grant ordering, CID, size, reset, torn RX, fragmented and incomplete packets, QRTR v1 control checks, deadline/close, prior v215 closure\n");

#include "reply-tests.inc"
#include "followup-tests.inc"
#include "service-tests.inc"
#include "fields-tests.inc"
#include "pd-state.inc"
#include "uim.inc"
#include "locator.inc"
}
