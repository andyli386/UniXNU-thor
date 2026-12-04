#include "ThorUsbHandoff.h"
#include <cassert>
#include <cstring>
#include <cstdio>
int main() {
    ThorUsb::Handoff ok{{0x90000000,32768},{0x90008000,65536},{1,0x0a600000,0,2},{2,0},true,true,true,true};
    assert(!ThorUsb::explain(ok));
    auto h=ok; h.status[0]=1; h.status[1]=0x800000000000000eULL;
    assert(strstr(ThorUsb::explain(h),"lookup"));
    h=ok; h.status[1]=1; assert(strstr(ThorUsb::explain(h),"stop"));
    h=ok; h.record[3]=0; assert(ThorUsb::explain(h));
    h=ok; h.record[2]=2; assert(ThorUsb::explain(h));
    h=ok; h.hasRecord=false; assert(ThorUsb::explain(h));
    h=ok; h.hasDma=false; assert(ThorUsb::explain(h));
    h=ok; h.dma[0]+=1; assert(ThorUsb::explain(h));
    h=ok; h.dma[0]=0xfffff000; assert(ThorUsb::explain(h));
    h=ok; h.audio[0]=h.dma[0]+4096; assert(ThorUsb::explain(h));
    h=ok; h.hasStatus=false; assert(ThorUsb::explain(h));
    h=ok; h.status[0]=0; assert(ThorUsb::explain(h));
    h=ok; h.record[3]=3; assert(!ThorUsb::explain(h));
    puts("13 USB handoff cases passed");
}
