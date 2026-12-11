#include "../device/drivers/PongPower/ThorWifiPcie.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>
using namespace ThorWifiPcie;
struct Io {
    uint32_t collapse=0xa3, gates=0x40000, d=0x22f001;
    bool stuckPower=false, stuckClock=false, refuseDomain=false, refuseGates=false;
    bool keepGates=false, foreignVote=false, staleGates=false, noDomain=false;
    unsigned delayUs=0, gateReads=0;
    std::vector<unsigned> writes;
    uint32_t read(unsigned off) {
        if (off==collapseVote)return collapse;
        if (off==gateVote){++gateReads;if (staleGates && gateReads==2) gates|=4;return gates;}
        if (off==domain)return noDomain?UINT32_MAX:d;
        unsigned b=off==0x7b020?1:off==0x7b028?2:off==0x7b030?4:off==0x7b01c?32:0;
        assert(b);
        return !stuckClock && (gates&b) ? 1 : clockOff;
    }
    void write(unsigned off,uint32_t val){
        writes.push_back(off);
        if (off==collapseVote){
            if(!refuseDomain){collapse=val; if(!stuckPower && !(collapse&1)) d|=powerOn;}
        } else {
            assert(off==gateVote);
            if(!refuseGates && (!keepGates || (val&busMask)==busMask)) gates=val;
        }
    }
    void delay(unsigned n){delayUs+=n;if(foreignVote){collapse|=0x100;gates|=0x1000000;}}
};
void check(Io &io, bool cx, const char *name, bool restored, unsigned count){
    const Result r=exerciseHostBus(io,cx);
    assert(!strcmp(r.state,name) && r.restored==restored && io.writes.size()==count && io.delayUs<900);
    if(!strcmp(name,"bus-clocked")) assert(r.runningGates==busMask);
}
int old_clock_tests(){
    {Io i;check(i,true,"bus-clocked",true,4);assert(i.gates==0x40000 && i.collapse==0xa3);}
    {Io i;i.foreignVote=true;check(i,true,"bus-clocked",true,4);assert(i.collapse==0x1a3&&i.gates==0x1040000);}
    {Io i;i.collapse&=~1U;i.d|=powerOn;i.gates|=busMask;check(i,true,"bus-clocked",true,0);}
    {Io i;i.gates|=5;check(i,true,"bus-clocked",true,4);assert(i.gates==0x40005);}
    {Io i;i.stuckPower=true;check(i,true,"domain-timeout",true,2);}
    {Io i;i.stuckClock=true;check(i,true,"clock-timeout",true,4);}
    {Io i;i.refuseDomain=true;check(i,true,"domain-vote-failed",true,2);}
    {Io i;i.refuseGates=true;check(i,true,"gate-vote-failed",true,4);}
    {Io i;i.keepGates=true;check(i,true,"bus-clocked",false,3);assert(i.collapse==0xa2);}
    {Io i;check(i,false,"parent-unavailable",false,0);}
    {Io i;i.noDomain=true;check(i,true,"invalid-handoff",false,0);}
    {Io i;i.d|=2;check(i,true,"invalid-handoff",false,0);}
    {Io i;i.d|=4;check(i,true,"invalid-handoff",false,0);}
    {Io i;i.collapse&=~1U;check(i,true,"existing-vote-off",false,0);}
    {Io i;i.staleGates=true;check(i,true,"gate-handoff-changed",false,1);}
    {Io i;i.gates=UINT32_MAX;check(i,true,"invalid-handoff",false,0);}
    puts("16 host vote/clock, timing, ownership, concurrent unrelated bits and rollback paths passed");
    return 0;
    return 0;
}
