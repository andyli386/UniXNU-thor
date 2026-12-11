#include "../device/drivers/PongPower/ThorWifiPcie.h"
#include <cassert>
#include <cstring>
#include <cstdio>
using namespace ThorWifiPcie;

struct Board {
    uint32_t mux = 0x102, vote = 0x27, branch = 0x80000000;
    unsigned writes = 0;
    bool rejectSelect=false, rejectRestore=false, gateWakes=false, foreignBit=false, readLost=false;
    uint32_t read(unsigned offset) {
        if (offset==pipeMuxReg) {
            if (writes && readLost) return UINT32_MAX;
            if (writes && foreignBit) mux |= 0x400;
            return mux;
        }
        if (offset==gateVote) return vote | (gateWakes && writes ? pipeGate : 0);
        if (offset==pipeCbcr) return branch;
        assert(offset==0x62000 || offset==0x7b08c || offset==0x7b048 ||
               offset==0x7b04c || offset==0x7b044);
        return offset;
    }
    void write(unsigned offset, uint32_t value) {
        assert(offset==pipeMuxReg && pipeIsIdle(read(gateVote),read(pipeCbcr)));
        assert(!((mux ^ value) & ~pipeSel));
        ++writes;
        if (value & pipeSel ? !rejectRestore : !rejectSelect) mux=value;
    }
    PipeParent run(bool unwind=true) {
        PipeParent p;
        assert(exercisePipeParent(*this,p)==unwind);
        assert(p.nocVotes==0x62000 && p.rateBranch==0x7b044);
        return p;
    }
};
int main() {
    {Board b; auto p=b.run(); assert(!strcmp(p.state,"external-selected") && p.attempted && p.restored && b.writes==2 && b.mux==0x102);}
    {Board b;b.foreignBit=true;auto p=b.run(); assert(p.restored && b.mux==0x502);}
    {Board b;b.mux=0;auto p=b.run();assert(!strcmp(p.state,"external-inherited") && !b.writes);}
    {Board b;b.mux=1;auto p=b.run();assert(!strcmp(p.state,"source-unknown") && !b.writes);}
    {Board b;b.mux=UINT32_MAX;assert(!b.run().attempted);}
    {Board b;b.vote|=pipeGate;assert(!b.run().attempted);}
    {Board b;b.branch=0;assert(!b.run().attempted);}
    {Board b;b.branch=clockOff|1;assert(!b.run().attempted);}
    {Board b;b.vote=UINT32_MAX;assert(!b.run().attempted);}
    {Board b;b.branch=UINT32_MAX;assert(!b.run().attempted);}
    {Board b;b.rejectSelect=true;auto p=b.run();assert(!strcmp(p.state,"select-unconfirmed") && p.restored && b.writes==1);}
    {Board b;b.rejectRestore=true;auto p=b.run(false);assert(!strcmp(p.state,"restore-unconfirmed") && b.writes==2);}
    {Board b;b.readLost=true;auto p=b.run(false);assert(!p.restored && b.writes==1);}
    {Board b;b.gateWakes=true;auto p=b.run(false);assert(!strcmp(p.state,"gate-changed") && !p.restored && b.writes==1);}
    puts("PASS 14 PIPE mux hardware-handoff, busy/invalid/inherited/unknown, foreign fields, dropped writes and retention cases");
}
