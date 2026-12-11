#include "ThorMssVersion.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <vector>
using namespace ThorMssVersion;
constexpr unsigned desc=0xdf030,tx=0xdf080,rx=0xe31d8;
struct Port {
    QcomMssGlinkSample ring{};
    std::array<uint32_t,4096> to{},from{};
    bool ready=true,time=true;
    unsigned epochAt=0,snap=0,kicks=0;
    std::vector<unsigned> actions;
    Port(){
        ring.part_offset=0xdf000;ring.part_size=507904;ring.present=3;
        ring.desc_offset=desc;ring.tx_offset=tx;ring.size[0]=32;ring.size[1]=16384;
    }
    bool live(){return ready;} bool inTime(){return time;}
    int snapshot(QcomMssGlinkSample &out){out=ring;if(++snap==epochAt)out.rx_offset+=32;return 0;}
    uint32_t read(unsigned at){
        assert(at>=rx && at<rx+16384 && !(at&3));return from[(at-rx)/4];
    }
    void write(unsigned at,unsigned v){
        if(at==desc+8){assert(!actions.empty()&&actions.back()==1);actions.push_back(2);ring.cursor[2]=v;}
        else if(at==desc+4){assert(!actions.empty()&&actions.back()==4);actions.push_back(5);ring.cursor[1]=v;}
        else {assert(at>=tx && at<tx+16384 && !(at&3));actions.push_back(3);to[(at-tx)/4]=v;}
    }
    void beforeConsume(){actions.push_back(1);}
    void beforePublish(){assert(actions.size()>=2&&actions.back()==3&&actions[actions.size()-2]==3);actions.push_back(4);}
    void kick(){assert(actions.back()==5);actions.push_back(6);++kicks;}
    void remote(unsigned cmd,unsigned ver,unsigned f){
        ring.present=7;ring.size[2]=16384;ring.rx_offset=rx;
        const auto pos=ring.cursor[3];from[pos/4]=(ver<<16)|cmd;from[pos/4+1]=f;ring.cursor[3]+=8;
    }
};
struct Test {
    Port p; Session s;
    Test(){s.cold=p.ring;p.remote(0,1,7);}
    State next(){return step(s,p);}
    void offer(){assert(next()==State::Wait && s.bound && s.offers==1 && p.kicks==1 && !s.rxTail);}
    void peer(){assert(next()==State::Wait && s.sentAck==1 && s.rxTail==8);assert(p.to[0]==0x10000 && !p.to[1] && p.to[2]==0x10001 && !p.to[3]);}
};
int main(){
    Test t;t.offer();t.peer();
    t.p.remote(1,1,0);assert(t.next()==State::Wait&&!t.s.matchingAck);t.p.ring.cursor[0]=8;
    assert(t.next()==State::Wait&&t.s.matchingAck);assert(t.next()==State::Wait);
    t.p.ring.cursor[0]=16;assert(t.next()==State::Agreed&&t.s.frames==4&&t.p.kicks==2);
    assert(t.s.log[0].tx&&t.s.log[0].cmd==0&&!t.s.log[1].tx&&t.s.log[1].features==7&&t.s.log[2].cmd==1&&!t.s.log[3].tx);
    Test u;u.offer();u.peer();u.p.ring.cursor[0]=16;u.p.remote(2,5,7);
    assert(u.next()==State::Blocked&&u.s.blockedCmd==2&&u.s.rxTail==8&&u.p.kicks==2);
    Test bad;bad.p.remote(1,1,0);assert(bad.next()==State::Missing&&!bad.p.kicks);
    Test stale;stale.s.cold.present=7;assert(stale.next()==State::NoCold&&!stale.p.kicks);
    Test wrong;wrong.p.ring.tx_offset+=32;assert(wrong.next()==State::Epoch&&!wrong.p.kicks);
    Test overlap;overlap.p.ring.rx_offset=tx+8;assert(overlap.next()==State::Epoch&&!overlap.p.kicks);
    Test time;time.p.time=false;assert(time.next()==State::Timeout&&!time.p.kicks);
    Test epoch;epoch.p.epochAt=2;assert(epoch.next()==State::Epoch&&!epoch.p.kicks);
    Test partial;partial.p.ring.cursor[3]=7;assert(partial.next()==State::Epoch&&!partial.p.kicks);
    Test lost;lost.offer();lost.p.ready=false;assert(lost.next()==State::Epoch&&lost.p.kicks==1);
    Test own;own.offer();own.p.ring.cursor[1]+=8;assert(own.next()==State::Epoch&&own.p.kicks==1);
    Test reg;reg.offer();reg.peer();reg.p.ring.cursor[0]=16;reg.p.remote(1,1,1);
    assert(reg.next()==State::Wait&&reg.s.offers==2&&!reg.s.matchingAck);
    reg.p.remote(1,1,0);assert(reg.next()==State::Wait&&!reg.s.matchingAck);
    reg.p.ring.cursor[0]=24;assert(reg.next()==State::Wait&&reg.s.matchingAck);
    assert(reg.next()==State::Agreed);
    Test limit;limit.offer();limit.peer();
    for(unsigned n=0;n<2;++n){limit.p.ring.cursor[0]=limit.s.txHead;limit.p.remote(1,1,7);assert(limit.next()==State::Wait);}
    limit.p.ring.cursor[0]=limit.s.txHead;limit.p.remote(1,1,7);
    assert(limit.next()==State::Budget&&limit.s.offers==3&&limit.s.rxTail==24);
    Test zero;zero.offer();zero.peer();zero.p.ring.cursor[0]=16;zero.p.remote(1,0,0);
    assert(zero.next()==State::Unsupported&&zero.s.rxTail==8);
    Test ident;ident.offer();ident.p.ring.rx_offset+=64;assert(ident.next()==State::Epoch);
    Test rollback;rollback.offer();rollback.peer();rollback.p.ring.cursor[3]=0;assert(rollback.next()==State::Epoch);
    Test unknown;unknown.offer();unknown.peer();unknown.p.ring.cursor[0]=16;unknown.p.remote(9,0,4096);
    assert(unknown.next()==State::Blocked&&unknown.s.rxTail==8&&unknown.p.kicks==2);
    puts("PASS captured VERSION(1,7), independent peer ACK and remote TX drain; ownership/epoch reset/deadline, bounded reoffers, unsupported and unknown frames, producer/consumer ordering");
}
