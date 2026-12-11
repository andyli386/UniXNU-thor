#include "ThorBatteryReading.h"
#include <initializer_list>
#include <cassert>
#include <cstdio>
using namespace ThorGauge;
static bool reply(Cycle &c, uint32_t v, uint32_t error=0) {
    uint32_t p[6]; c.request(p);
    assert(p[2]==0x30 || p[2]==0x32);
    p[3]=p[4]; p[4]=v; p[5]=error;
    c.sent=true; return c.answer(reinterpret_cast<const uint8_t *>(p),sizeof p);
}
int main() {
    uint32_t d[4] = {0,0,0,8};
    assert(initialVersion(d,16384,16384,0x10000));
    for(unsigned i=0;i<3;++i) { d[i]=8;assert(!initialVersion(d,16384,16384,0x10000));d[i]=0; }
    for(uint32_t bad : {0u,7u,9u,16384u}) { d[3]=bad;assert(!initialVersion(d,16384,16384,0x10000)); }
    d[3]=8;
    assert(!initialVersion(d,1024,16384,0x10000));
    assert(!initialVersion(d,16384,16384,0x10002));
    for(uint32_t raw : {0u,1u,50u,9900u,9911u,10000u}) {
        Cycle c;
        assert(!c.measured()); assert(reply(c,1)); assert(!c.measured());
        assert(reply(c,raw)); assert(c.measured()); assert(c.percent()==(raw+50)/100);
        assert(reply(c,1)); assert(reply(c,1)); assert(c.cursor==FieldCount);
    }
    for(uint32_t bad : {10001u,0xffffffffu}) {
        Cycle c; assert(reply(c,1)); assert(reply(c,bad)); assert(!c.measured());
    }
    Cycle c; assert(reply(c,0)); assert(reply(c,10000)); assert(!c.measured());
    c={}; assert(reply(c,1)); assert(reply(c,10000,1)); assert(!c.measured());
    c={};
    uint32_t ok[] = {32778,1,0x30,2,1,0};
    assert(!c.answer(reinterpret_cast<uint8_t *>(ok),24));
    c.sent=true;
    for (unsigned i=0;i<4;++i) {
        ok[i]^=1;
        assert(!c.answer(reinterpret_cast<uint8_t *>(ok),24));assert(c.cursor==0 && c.sent);
        ok[i]^=1;
    }
    assert(!c.answer(reinterpret_cast<uint8_t *>(ok),20));
    assert(c.answer(reinterpret_cast<uint8_t *>(ok),24));
    assert(!c.answer(reinterpret_cast<uint8_t *>(ok),24));
    c={}; unsigned disabled=0;
    assert(!c.retireOptional(disabled)); assert(reply(c,1)); assert(reply(c,9980));
    assert(c.retireOptional(disabled)); assert(c.retireOptional(disabled)); assert(c.measured());
    c={}; c.skipDisabled(disabled); assert(c.cursor==Present); assert(reply(c,1));
    assert(reply(c,0)); c.skipDisabled(disabled); assert(c.cursor==FieldCount && c.measured() && c.percent()==0);
    puts("passed: edge ownership, matching fresh replies, present/absent/error, 0..100% and invalid ranges");
}
