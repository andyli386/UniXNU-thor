#include "clock-v222.cpp.inc"
#include "../device/drivers/PongPower/ThorModemArc.h"
#include "cmddb-base.cpp.inc"

struct AuxBoard : Io {
    uint32_t cfg=0, ref=clockOff;
    bool refuse=false, stuck=false, refuseDrop=false, lostRead=false, changed=false;
    bool foreign=false, otherOwner=false, rootStuck=false, dirty=false;
    bool invalidVote=false;
    unsigned writesAux=0,writesRef=0;
    std::vector<char> order;
    uint32_t read(unsigned off) {
        if (off==refBranch) return ref;
        if(off==auxCfg) return (changed && writesAux ? 0x500:cfg);
        if(off==auxCmd) return (rootStuck || (!(gates&auxVote)&&!otherOwner) ? clockOff:0) | (dirty?0x10:0);
        if(off==auxCbcr) return (stuck || (!(gates&auxVote)&&!otherOwner) ? clockOff:0)|0x220;
        if(off==0x7b000 || off==0x7b060) return 0;
        if(off==gateVote) {
            if((lostRead && writesAux) || (invalidVote && !(ref&clockOff)))return UINT32_MAX;
            if(foreign && writesAux)gates|=0x4000000;
        }
        return Io::read(off);
    }
    void write(unsigned off,uint32_t val) {
        if(off==refBranch){++writesRef;order.push_back(val&1?'R':'r');ref=val&1?val&~clockOff:val|clockOff;return;}
        if(off==gateVote && ((gates^val)&auxVote)){
            assert((gates&busMask)==busMask && (ref&0x80000001)==1 && (d&powerOn));
            order.push_back(val&auxVote?'A':'a');++writesAux;
            if((val&auxVote)?refuse:refuseDrop)return;
        }
        if(off==gateVote && !(val&busMask))order.push_back('b');
        Io::write(off,val);
    }
};
struct Trial {Result bus; Reference ref; AuxClock aux;};
Trial check(AuxBoard &b,bool rails=true) {
    Trial t{};
    t.bus=exerciseHostBus(b,true,[&]{return exerciseReference(b,t.ref,[&]{return exerciseAux(b,t.aux,rails);});});
    return t;
}
void is(const char *a,const char *b) {assert(!strcmp(a,b));}
int main(){
    old_clock_tests();
    legacy_cmd_tests();
    {AuxBoard b;auto t=check(b);is(t.aux.state,"aux-clocked");
     assert(t.aux.source==0 && t.aux.owned && t.aux.restored && t.ref.restored && t.bus.restored);
     assert((b.order==std::vector<char>{'R','A','a','r','b'}));}
    {AuxBoard b;b.cfg=0x100001;auto t=check(b);is(t.aux.state,"aux-clocked");assert(b.cfg==0x100001);}
    {AuxBoard b;b.gates|=auxVote;auto t=check(b);is(t.aux.state,"aux-clocked");assert(!t.aux.owned && t.aux.restored && !b.writesAux && (b.gates&auxVote));}
    {AuxBoard b;b.ref=1;auto t=check(b);is(t.aux.state,"aux-clocked");assert(t.aux.restored && !b.writesRef);}
    {AuxBoard b;b.otherOwner=true;auto t=check(b);is(t.aux.state,"aux-clocked");assert(t.aux.restored && !((t.aux.after)&auxVote));}
    {AuxBoard b;b.foreign=true;auto t=check(b);assert(t.aux.restored && (b.gates&0x4000000));}
    for(uint32_t cfg:{2U,0x500U,0x2000U,UINT32_MAX}){
        AuxBoard b;b.cfg=cfg;auto t=check(b);is(t.aux.state,"source-unconfirmed");assert(!b.writesAux && t.ref.restored && t.bus.restored);}
    {AuxBoard b;b.dirty=true;auto t=check(b);is(t.aux.state,"source-unconfirmed");assert(!b.writesAux);}
    {AuxBoard b;auto t=check(b,false);is(t.aux.state,"rails-unconfirmed");assert(!b.writesAux && t.aux.before==UINT32_MAX);}
    {AuxBoard b;b.invalidVote=true;auto t=check(b);is(t.aux.state,"bus-vote-unconfirmed");assert(!b.writesAux);}
    {AuxBoard b;b.refuse=true;auto t=check(b);is(t.aux.state,"aux-vote-unconfirmed");assert(t.aux.restored && t.ref.restored && t.bus.restored);}
    {AuxBoard b;b.stuck=true;auto t=check(b);is(t.aux.state,"aux-timeout");assert(t.aux.restored && t.bus.restored && b.delayUs<600);}
    {AuxBoard b;b.rootStuck=true;auto t=check(b);is(t.aux.state,"aux-timeout");assert(t.aux.restored && t.bus.restored);}
    {AuxBoard b;b.changed=true;auto t=check(b);is(t.aux.state,"source-changed");assert(t.aux.restored && t.bus.restored);}
    for(bool existing:{false,true}){
        AuxBoard b;if(existing)b.ref=1;b.refuseDrop=true;auto t=check(b);is(t.aux.state,"aux-clocked");
        is(t.bus.state,"child-restore-failed");assert(!t.aux.restored && !t.bus.restored && (b.ref&1) && (b.gates&auxVote) && (b.d&powerOn));}
    {AuxBoard b;b.lostRead=true;auto t=check(b);is(t.aux.state,"aux-vote-unconfirmed");assert(!t.aux.restored && !t.bus.restored && (b.ref&1));}
    {AuxBoard b;b.stuckPower=true;auto t=check(b);is(t.aux.state,"not-run");assert(!b.writesAux && !b.writesRef);}
    {auto db=valid();auto *p=db.data();put16(p+14,4);auto *ent=p+144+72;
     memcpy(ent,"mx.lvl",7);put32(ent+16,0x30010);put16(ent+20,10);put16(ent+22,40);
     auto *v=p+144+0x100+40;put16(v+2,0x80);put16(v+4,0x100);put16(v+6,0x180);
     const ThorCmdRailSpec targets[]={{"mx.lvl",256,false},{"cx.lvl",256,false}};
     ThorModemRail w[2]{};
     auto run=[&]{return thorCmdReadRails(p,db.size(),targets,w);};
     assert(run()==kThorCmdOk && w[0].corner==2 && w[0].highest==3 && w[1].corner==2);
     put16(v+4,0x20);assert(run()==kThorCmdCornerMissing);
     ThorModemCmdDb modem{};assert(thorModemCmdDbRead(p,db.size(),modem)==kThorCmdOk);
     put16(v+4,0x100);put32(ent+16,0x30000);assert(run()==kThorCmdDuplicate);
     put32(ent+16,0x30010);memcpy(ent,"cx.lvl",7);assert(run()==kThorCmdDuplicate);}
    {ThorModemArc owner;auto *mx=owner.find(0x30010);assert(mx && !mx->known);
     assert(owner.legacy(0x30010,8,[](uint32_t,uint32_t v){return v==8;}));assert(mx->known && mx->ack==8);
     assert(!owner.legacy(0x30010,0,[](uint32_t,uint32_t){return false;}));assert(!mx->known);
     assert(owner.legacy(0x30010,0,[](uint32_t,uint32_t v){return !v;}));assert(mx->known && mx->ack==0 && !mx->retainedFloor);}
    puts("PASS AUX 19.2 MHz XO selection, root/CBCR/owned vote, inherited/foreign votes, malformed rate, dirty update, absent rail and reference, timeouts, failure retention and unwind");
    puts("PASS RC0 MX/CX CMD DB level 256, mixed modem inputs, shared MX validity, release and error transitions");
    return 0;
}
