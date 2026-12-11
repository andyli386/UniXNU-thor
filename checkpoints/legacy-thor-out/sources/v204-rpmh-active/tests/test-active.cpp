#include "ThorActiveTcs.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>
struct Model {
    using T=ThorActiveTcs;
    unsigned reg[0x10000/4] = {};
    int active = -1;
    bool stuck=false, stale=false, late=false, noIrq=false;
    unsigned delayed=0, writes=0, allowed=7;
    Model() {
        reg[0]=2u<<16; reg[3]=(8u<<12)|(16u<<27);
        reg[T::irqEnable/4]=0xb7;
        for(unsigned i=0;i<8;++i) { set(T::base(i)+0x18,1); set(T::base(i)+0x10,37); }
    }
    void set(unsigned r,unsigned v){reg[r/4]=v;}
    unsigned read(unsigned r) { assert(r < T::base(3)); return reg[r/4]; }
    void write(unsigned r,unsigned v) {
        ++writes; assert(r<T::base(3));
        if(r==T::irqClear){ assert(!(v & ~allowed)); set(T::irqStatus,read(T::irqStatus)&~v); return; }
        if(r==T::irqEnable) {assert(!((v^read(r))&~allowed)); set(r,v); return;}
        unsigned id=(r-0xd00)/0x2a0; assert(allowed&(1u<<id)); unsigned b=T::base(id);
        set(r,v);
        if(r!=b+0x14 || v!=(T::mode|T::trigger)) return;
        active=int(id); set(b+0x3c, stale?T::completed:0);
        if(!stale){set(b+0x18,0); if(!late&&!stuck) complete();}
    }
    void complete() {unsigned b=T::base(active);set(b+0x18,1);set(b+0x3c,T::completed);
        if(!noIrq)set(T::irqStatus,read(T::irqStatus)|(1u<<active));}
    void delay(){ if(++delayed==10&&late&&!stuck) complete(); }
};
using T=ThorActiveTcs;
static void rejected(Model &m,const char*why){T t;auto err=t.vote(m,0x30000,9);assert(err&&strcmp(err,why)==0);assert(!m.writes&&!t.retained);}
int main() {
    unsigned runs=0;
    for(unsigned mask=0;mask<8;++mask)for(unsigned pending=0;pending<8;++pending)for(unsigned tr=0;tr<8;++tr) {
        Model m;T t;m.set(T::irqStatus,pending);
        for(unsigned i=0;i<3;++i){unsigned b=T::base(i);if(mask&(1u<<i))m.set(b+0x1c,1);if(tr&(1u<<i))m.set(b+0x14,T::mode|T::trigger);}
        unsigned free=7&~(mask|pending|tr);m.allowed=free?free&-free:0;
        const char *err=t.vote(m,0x30000,9);
        if(free){unsigned b=T::base(t.selected);assert(!err&&!t.retained&&!(m.read(b+0x1c))&&m.read(b+0x10)==37&&m.read(T::irqStatus)==pending&&m.read(T::irqEnable)==0xb7);}
        else assert(err&&!m.writes);
        ++runs;
    }
    Model busy;busy.set(T::base(1)+0x18,0);rejected(busy,"active-state-unverified");
    Model conflict;conflict.set(T::base(2)+0x1c,0x8000);conflict.set(T::base(2)+0x34+15*20,0x30000);rejected(conflict,"active-address-in-use");
    Model caps;caps.set(0,3u<<16);rejected(caps,"layout-unverified");
    Model zero;zero.set(0,0);rejected(zero,"layout-unverified");
    Model stale;T t1;stale.stale=true;
    assert(t1.vote(stale,0x30000,9)&&t1.retained&&stale.read(T::base(0)+0x1c)==1);unsigned writes=stale.writes;
    assert(!strcmp(t1.vote(stale,0x30060,7),"prior-transaction-retained")&&stale.writes==writes);
    Model slow;T t2;slow.late=true;slow.noIrq=true;assert(!t2.vote(slow,0x30000,9)&&!t2.retained);
    Model timeout;T t3;timeout.stuck=true;assert(t3.vote(timeout,0x30000,9)&&t3.retained);
    puts("PASS 512 active selection combinations plus conflict, caps, busy, stale ACK, timeouts, fresh completion and retention");
}
