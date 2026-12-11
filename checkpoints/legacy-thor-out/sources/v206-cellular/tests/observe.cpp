#include "ThorStagedBcm.h"
#include <initializer_list>
#include <cassert>
#include <cstdio>

struct Reader {
    uint32_t regs[0x3000/4] = {};
    unsigned count = 0, change = ~0u, changeRead = 2, hits = 0;
    Reader() { regs[0]=0x20700; regs[3]=0x800c8104; }
    uint32_t read(unsigned off) {
        ++count;
        assert(off == 0 || off == 12 ||
               (off >= ThorActiveTcs::base(3) && off < ThorActiveTcs::base(7)));
        if(off == change && ++hits == changeRead) regs[off/4] ^= 1;
        return regs[off/4];
    }
    void command(unsigned id, unsigned pos, uint32_t addr, uint32_t word, uint32_t msg=0x10108) {
        unsigned b=ThorActiveTcs::base(id);
        regs[(b+0x1c)/4] |= 1u<<pos;
        regs[(b+0x30+20*pos)/4]=msg;
        regs[(b+0x34+20*pos)/4]=addr;
        regs[(b+0x38+20*pos)/4]=word;
    }
};
int main() {
    uint32_t addr[]={0x50058,0x50000,0x5003c,0x5001c,0x50010,0x50004};
    unsigned cases=0;
    for(unsigned id=3;id<=6;id++) for(unsigned pos=0;pos<16;pos++) for(unsigned i=0;i<6;i++) {
        Reader r;
        uint32_t value=0x60000000 | (i<<14) | pos;
        r.command(id,pos,addr[i],value,(pos&1)?0x10008:0x10108);
        ThorStagedBcm v;assert(v.collect(r,addr));
        auto &s=v.sets[(id-3)/2];
        assert(s.seen==(1u<<i)&&s.words[i]==value&&!s.unsupported&&!s.duplicate&&!s.unstable);
        assert(!v.sets[1-(id-3)/2].seen);
        ++cases;
    }
    ThorStagedBcm v;
    Reader empty;assert(v.collect(empty,addr)&&!v.sets[0].seen&&!v.sets[1].seen);
    Reader malformed;malformed.regs[(ThorActiveTcs::base(6)+0x1c)/4]=1u<<17;
    assert(v.collect(malformed,addr)&&v.sets[1].malformed==2&&!v.sets[1].seen);
    Reader stale;stale.command(3,0,addr[0],123);stale.regs[(ThorActiveTcs::base(3)+0x1c)/4]=0;
    assert(v.collect(stale,addr)&&!v.sets[0].seen);
    for(unsigned off:{0x30u,0x34u,0x38u,0x1cu}) {
        Reader race;race.command(4,0,addr[1],123);race.command(3,0,addr[2],234);
        race.change=ThorActiveTcs::base(4)+off;
        assert(v.collect(race,addr)&&v.sets[0].unstable==2&&v.sets[0].seen==(1u<<2));
    }
    Reader mixed;mixed.command(3,0,addr[0],0);mixed.command(4,15,addr[0],0x60000000);
    mixed.command(3,1,0x500a0,7);mixed.command(5,15,addr[0],0);
    mixed.command(5,0,addr[1],0x80000000);mixed.command(6,0,addr[3],7,8);
    assert(v.collect(mixed,addr)&&v.sets[0].seen==1&&v.sets[0].duplicate==1);
    assert(v.sets[1].seen==11&&v.sets[1].unsupported==10&&!v.sets[1].duplicate);
    Reader wrong;wrong.regs[0]=0x30600;assert(!v.collect(wrong,addr)&&wrong.count==2&&!v.sets[0].seen);
    wrong.regs[0]=0x20700;wrong.regs[3]=0x780c8104;assert(!v.collect(wrong,addr));
    wrong.regs[3]=0x800c8104;addr[5]=addr[1];assert(!v.collect(wrong,addr));
    std::printf("PASS %u resource/slot/command cases and invalid layout, stale, changed, missing, duplicate and malformed observations\n",cases);
}
