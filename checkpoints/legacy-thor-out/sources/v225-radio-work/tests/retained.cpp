#include <cstring>
#include "../device/drivers/PongPower/ThorModemArc.h"
#include <cassert>
#include <cstdio>

int main() {
    const ThorModemCmdDb db{1, {0x30000,6,9}, {0x30060,7,7}, {0x300b0,3,3}};
    auto acknowledge=[](uint32_t, uint32_t) { return true; };
    ThorModemArc owner{};
    assert(owner.retainedMask()==0);
    assert(owner.legacy(db.cx.address,9,acknowledge));
    assert(owner.legacy(0x30010,8,acknowledge));
    unsigned writes=0;
    auto result=owner.acquire(db,[&](uint32_t addr, uint32_t value) {
        assert((addr==db.mss.address && value==7) || (addr==db.xo.address && value==3));
        ++writes;
        return true;
    });
    assert(writes==2 && result.inherited==1 && result.sent==6 && result.acknowledged==7);
    assert(owner.find(0x30010)->ack==8 && owner.find(0x30010)->retainedFloor==0);
    assert(owner.retainedMask()==ThorModemArc::allRetained);
    assert(!owner.legacy(0x30010,0,[](uint32_t,uint32_t){return false;}));
    assert(owner.retainedMask()==7 && !owner.find(0x30010)->known);
    assert(owner.legacy(0x30010,0,acknowledge));
    assert(owner.find(0x30010)->ack==0 && owner.retainedMask()==7);

    // An absent, insufficient, or unconfirmed required vote blocks PAS.
    for (unsigned i=0;i<ThorModemArc::railCount;++i) {
        const auto expected=7u & ~(1u<<i);
        ThorModemArc copy=owner;
        const auto addr=copy.votes[i].address;
        auto *v=copy.find(addr);
        v->retainedFloor=0;
        assert(copy.retainedMask()==expected);
        copy=owner;
        v=copy.find(addr);
        v->ack=v->retainedFloor-1;
        assert(copy.retainedMask()==expected);
        copy=owner;
        assert(!copy.legacy(addr,0,[](uint32_t,uint32_t){return false;}));
        assert(copy.retainedMask()==expected);
        const auto floor=owner.find(addr)->retainedFloor;
        assert(copy.legacy(addr,0,[floor](uint32_t,uint32_t value){return value==floor;}));
        assert(copy.retainedMask()==7);
    }
    // No MX acknowledgement is needed by the modem, even on a cold host.
    ThorModemArc noMx{};
    assert(noMx.legacy(db.cx.address,9,acknowledge));
    assert(noMx.acquire(db,acknowledge).acknowledged==7 && noMx.retainedMask()==7);
    assert(!noMx.find(0x30010)->known && !noMx.find(0xdead));
    std::puts("v224 1/6/7 rail sequence, MX unknown/failure/drop, CX/MSS/XO missing floor, under-ack, failed write and recovery passed");
}
