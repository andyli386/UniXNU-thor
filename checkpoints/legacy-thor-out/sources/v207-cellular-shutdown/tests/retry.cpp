#include "ThorPasProbe.h"
#include <cassert>
#include <initializer_list>
#include <cstdio>
using namespace ThorPasProbe;
int main() {
    for (unsigned until=1;until<=52;until++) {
        unsigned calls=0,sleeps=0;
        bool ok=stopOwned([&](unsigned attempt){
            assert(attempt==++calls);
            return classifyShutdown(true, attempt==until?0:4291821496LL, 0);
        },[&](unsigned ms){assert(ms==100);++sleeps;});
        assert(ok==(until<=51));assert(calls==(until<=51?until:51));assert(sleeps==calls-1);
    }
    constexpr int64_t raw[]={4291821496LL,-3145800,-2004,-2006,-2005,-1,-12,1,2,3,0,0x7ffcfffb8LL};
    for(bool direct: {false,true}) for (int64_t x0:raw) for (uint64_t x1:{0u,7u}) {
        auto state=classifyShutdown(direct,x0,x1);
        if(!x0&&!x1)assert(state==StopResult::Confirmed);
        else if(direct&&(x0==4291821496LL||x0==-3145800)&&!x1)assert(state==StopResult::ReturnedRefusal);
        else assert(state==StopResult::Unknown);
    }
    unsigned calls=0;
    assert(!stopOwned([&](unsigned){++calls;return classifyShutdown(false,4291821496LL,0);},[](unsigned){assert(false);}));
    assert(calls==1);
    puts("PASS 52 recovered/exhausted retry positions, raw ABI/continuation/error matrix, 100ms spacing; at most 51 submissions; no AUTH or STOP replay");
}
