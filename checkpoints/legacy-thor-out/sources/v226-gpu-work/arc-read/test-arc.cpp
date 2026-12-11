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

#include "ThorAdspArcRead.h"
using T=ThorActiveTcs;
struct ReadModel:Model {
    unsigned resp=0, reads=0, words=0, msgs=0, valueWrites=0, addresses=0;
    bool refuseRetire=false, sawAck=false;
    unsigned read(unsigned r) {
        if(active>=0 && r==T::base((unsigned)active)+0x40) {
            unsigned b=T::base((unsigned)active);
            assert((Model::read(T::irqStatus)&(1u<<active)) && Model::read(b+0x3c)==T::completed && Model::read(b+0x14)==(T::mode|T::trigger));
            sawAck=true;++reads;return resp;
        }
        return Model::read(r);
    }
    void write(unsigned r,unsigned v) {
        for(unsigned i=0;i<3;i++) {
            const auto b=T::base(i);
            if(r==b+0x38)++valueWrites;
            if(r==b+0x30){msgs++;words=v;}
            if(r==b+0x34){addresses++;assert(v==0x30004 || v==0x30000 || v==0x30010);}
            if(r==b+0x14 && sawAck && refuseRetire && v==T::mode)return;
        }
        Model::write(r,v);
    }
};
int main(){
    constexpr uint32_t addr=0x30004;
    unsigned cases=0;
    for(unsigned val=0;val<16;++val)for(unsigned irqOff=0;irqOff<2;++irqOff)for(unsigned slot=1;slot<3;++slot){
        ReadModel io;ThorActiveTcs sender;io.resp=val;io.late=true;
        for(unsigned n=1;n<slot;++n)io.set(T::base(n)+0x1c,1);
        unsigned irq=0xb7;if(irqOff)irq&=~(1u<<slot);io.set(T::irqEnable,irq);
        uint32_t out=123;auto err=thorAdspArcRead(sender,io,addr,out);
        assert(!err && !sender.retained && sender.selected==(int)slot && io.words==0x108);
        assert(io.reads==1 && io.msgs==1 && io.addresses==1 && io.valueWrites==0 && out==val && io.read(T::irqEnable)==irq);cases++;
    }
    for(unsigned behavior=0;behavior<4;++behavior){
        ReadModel io;ThorActiveTcs sender;uint32_t out=77;
        if(behavior==0)io.stale=true;
        if(behavior==1){io.late=true;io.noIrq=true;}
        if(behavior==2)io.stuck=true;
        if(behavior==3)io.refuseRetire=true;
        assert(thorAdspArcRead(sender,io,addr,out) && !sender.retained && sender.pendingArc[1]==addr && io.delayed<=200 && out==77 && io.reads==(behavior==3));
        const unsigned touched=io.writes;assert(sender.vote(io,addr,7) && io.writes==touched);
        io.refuseRetire=io.stuck=io.stale=io.noIrq=io.late=false;io.sawAck=false;
        assert(!sender.vote(io,0x30000,7) && sender.selected==0);
        assert(!sender.vote(io,0x30010,6) && sender.selected==0 && sender.pendingArc[1]==addr);cases++;
    }
    for(unsigned val:{16u,0xffffu,0xffffffffu}) {
        ReadModel io;ThorActiveTcs sender;io.resp=val;uint32_t out=77;
        assert(thorAdspArcRead(sender,io,addr,out) && !sender.retained && io.reads==1 && out==77);cases++;
    }
    for(unsigned bad:{0u,1u,0x30006u}){ReadModel io;ThorActiveTcs s;uint32_t out=77;assert(thorAdspArcRead(s,io,bad,out)&&!io.writes&&out==77);cases++;}
    { ReadModel io;ThorActiveTcs s;assert(!s.vote(io,addr,8)&&io.words==0x10108&&io.valueWrites==1&&io.reads==0);cases++;}
    for(unsigned val=0;val<16;++val){
        ReadModel io;ThorActiveTcs s;
        assert(!thorAdspArcWrite(s,io,addr,val)&&s.selected==1&&io.words==0x10108&&io.valueWrites==1&&io.reads==0);
        assert(io.read(T::base(1)+0x38)==val&&!s.pendingArc[1]);cases++;
    }
    for(unsigned failure=0;failure<3;++failure) {
        ReadModel io;ThorActiveTcs s;io.stale=failure==0;io.stuck=failure==1;io.late=io.noIrq=failure==2;
        assert(thorAdspArcWrite(s,io,addr,6)&&s.pendingArc[1]==addr&&!s.retained&&io.delayed<=200);
        unsigned prior=io.writes;assert(thorAdspArcWrite(s,io,addr,3)&&io.writes==prior);
        io.stale=io.stuck=io.late=io.noIrq=false;assert(!s.vote(io,0x30000,6)&&s.selected==0);cases++;
    }
    {ReadModel io;ThorActiveTcs s;assert(thorAdspArcWrite(s,io,addr,16)&&!io.writes);cases++;}
    printf("PASS %u read/retirement/invalid-domain cases; same-sender quarantine and legacy WRITE unchanged\n",cases);
}
