#include "../device/drivers/PongPower/ThorWifiPcie.h"
#include <cassert>
#include <cstdio>
#include <cstring>
using namespace ThorWifiPcie;
struct Fake {
    uint32_t vote = 0xe1a57f, rejectSet = 0, rejectClear = 0;
    uint32_t during = 0, cbcr0 = clockOff, cbcr1 = clockOff, cbcrTbu = clockOff;
    bool invalid = false, unreadableAfterAcquire = false;
    unsigned writes = 0, polls = 0, branchReads = 0;
    uint32_t read(unsigned reg) {
        if (reg == fabricVote) {
            ++polls;
            if (invalid || (unreadableAfterAcquire && polls >= 3)) return UINT32_MAX;
            return vote;
        }
        ++branchReads;
        if (reg == aggre0Cbcr) return cbcr0;
        if (reg == aggre1Cbcr) return cbcr1;
        assert(reg == tbuCbcr); return cbcrTbu;
    }
    void write(unsigned reg, uint32_t val) {
        assert(reg == fabricVote && ((val ^ vote) & ~fabricMask) == 0);
        ++writes;
        vote = (val & ~rejectSet) | (vote & rejectClear);
    }
    void delay(unsigned us) { assert(us == 10); vote |= during; }
};
int main() {
    for (unsigned n=0; n<8; ++n) {
        Fake f;
        if(n&1) f.vote |= 1U<<11;
        if(n&2) f.vote |= 1U<<12;
        if(n&4) f.vote |= 1U<<19;
        const uint32_t start=f.vote;
        f.during=1U<<24;
        Fabric x;
        assert(exerciseFabric(f,x) && x.restored);
        assert(!strcmp(x.state,"fabric-voted") && x.owned == (fabricMask & ~start));
        assert(f.branchReads==3 && f.writes==(x.owned?2U:0U));
        assert(f.vote == (start | f.during) && x.aggre0==clockOff);
    }
    Fake set; set.rejectSet=1U<<12;
    Fabric a; assert(exerciseFabric(set,a) && !strcmp(a.state,"vote-unconfirmed") && a.restored);
    assert(set.branchReads==0 && set.vote==a.before);
    Fake clear; clear.rejectClear=1U<<19;
    Fabric b; assert(!exerciseFabric(clear,b) && !b.restored && !strcmp(b.state,"restore-unconfirmed"));
    assert((clear.vote & fabricMask)==(1U<<19));
    Fake invalid; invalid.invalid=true;
    Fabric c; assert(exerciseFabric(invalid,c) && !strcmp(c.state,"vote-unavailable") && !invalid.writes);
    Fake missing; missing.unreadableAfterAcquire=true;
    Fabric d; assert(!exerciseFabric(missing,d) && !d.restored && missing.writes==1);
    Fake on; on.cbcr0=0x220; on.cbcr1=0x200; on.cbcrTbu=0;
    Fabric e; assert(exerciseFabric(on,e) && e.aggre0==0x220 && e.aggre1==0x200 && e.tbu==0);
    puts("PASS eight inherited vote combinations; gated and running branches; unrelated votes retained; refused and failed writes; unknown cleanup retains parents");
}
