#define main old_clock_tests
#include "clock-v222.cpp"
#undef main
// Io models GCC's shared vote and domain. The child's enable bit and running
// status are independent so dropped writes / late halt can be injected.
struct Board : Io {
    uint32_t ref = clockOff;
    bool unreadable = false, refuseAcquire = false, refuseRelease = false;
    bool halted = false, failReadsAfterSet = false, externalBits = false;
    unsigned nwrite = 0, naux = 0, nref = 0, releaseSeq = 0, gateDropSeq = 0, seq = 0;
    uint32_t read(unsigned off) {
        if (off == refBranch) {
            assert((d & powerOn) && (gates & busMask) == busMask);
            ++nref;
            if (unreadable || (failReadsAfterSet && nwrite)) return UINT32_MAX;
            if (externalBits && nwrite) ref |= 0x200U;
            return ref;
        }
        switch (off) {
        case 0x7b064: case 0x7b068: case 0x7b034: case 0x7b000: case 0x7b060:
            assert((d & powerOn) && (gates & busMask) == busMask);
            ++naux; return off;
        default: return Io::read(off);
        }
    }
    void write(unsigned off, uint32_t val) {
        ++seq;
        if (off != refBranch) {
            if (off == gateVote && (val & busMask) == 0) gateDropSeq = seq;
            Io::write(off,val); return;
        }
        ++nwrite;
        assert((gates & busMask) == busMask && (d & powerOn));
        if (val & 1U) {
            if (!refuseAcquire) ref = halted ? val | clockOff : val & ~clockOff;
        } else {
            releaseSeq = seq;
            if (!refuseRelease) ref = val | clockOff;
        }
    }
};
Result check(Board &b, Reference &ref, bool parent = true) {
    return exerciseHostBus(b,parent,[&](){return exerciseReference(b,ref);});
}
void state(const char* a,const char* b){assert(!strcmp(a,b));}
int main() {
    {Board b; Reference v; auto r=check(b,v); state(v.state,"ref-clocked");
     assert(v.before==clockOff && v.active==1 && v.after==clockOff && v.owned && v.restored && r.restored);
     assert(b.naux==5 && v.auxCfg==0x7b068 && v.coreReset==0x7b000 && b.nwrite==2 && b.releaseSeq<b.gateDropSeq);}
    {Board b; b.ref=1; Reference v; auto r=check(b,v);
     assert(!v.owned && v.restored && r.restored && b.nwrite==0 && b.ref==1);}
    {Board b; b.ref=clockOff|1; Reference v; auto r=check(b,v);
     state(v.state,"ref-timeout"); assert(!v.owned && v.restored && r.restored && b.nwrite==0);}
    {Board b; b.unreadable=true; Reference v; auto r=check(b,v);
     state(v.state,"ref-unreadable"); assert(!v.owned && !v.restored && !b.nwrite && r.restored);}
    {Board b; b.refuseAcquire=true;Reference v;auto r=check(b,v);state(v.state,"ref-vote-unconfirmed");
     assert(v.restored && r.restored && b.nwrite==1);}
    {Board b; b.halted=true;Reference v;auto r=check(b,v);state(v.state,"ref-timeout");
     assert(v.owned && v.restored && r.restored && b.nwrite==2);}
    {Board b; b.refuseRelease=true;Reference v; auto r=check(b,v);state(v.state,"ref-clocked");state(r.state,"child-restore-failed");
     assert(!v.restored && !r.restored && (b.gates&busMask)==busMask && !(b.collapse&1U));}
    {Board b;b.failReadsAfterSet=true;Reference v;auto r=check(b,v);state(v.state,"ref-vote-unconfirmed");
     assert(!r.restored && !v.restored && b.nwrite==1 && b.delayUs<700);}
    {Board b;b.externalBits=true;Reference v;auto r=check(b,v);assert(v.restored && r.restored && (b.ref&0x200U));}
    {Board b;b.stuckClock=true;Reference v;auto r=check(b,v);state(r.state,"clock-timeout");
     assert(!b.nref && !b.naux && !b.nwrite && r.restored);}
    {Board b;Reference v;auto r=check(b,v,false);state(r.state,"parent-unavailable");
     assert(!b.nref && !b.naux && !b.nwrite);}
    {Board b;b.stuckPower=true;Reference v;auto r=check(b,v);state(r.state,"domain-timeout");
     assert(!b.nref && !b.naux && !b.nwrite);}
    {Board b;b.collapse&=~1U;b.d|=powerOn;b.gates|=busMask;b.ref=1;Reference v;auto r=check(b,v);
     assert(!v.owned && r.ownedGates==0 && !r.ownsPower && !b.nwrite && b.writes.empty() && r.restored);}
    {ReferenceHandoff h; assert(!h.claim(false,9,3,true)); assert(h.claim(true,9,3,true));
     assert(!h.claim(false,9,3,true));}
    {ReferenceHandoff h; assert(!h.claim(true,9,0,true)); assert(!h.claim(false,9,2,true));
     assert(!h.claim(false,0,3,true)); assert(!h.claim(false,9,3,false));
     assert(h.claim(false,9,3,true)); assert(!h.claim(true,9,3,true));}
    puts("2 producer orders, repeated requests, absent CX, unknown XO or rejected stock CMD DB passed");
    puts("13 PCIe0 clock-reference acquisition, firmware handoff registers, timing, failure, nested unwind and ownership cases passed");
    return 0;
}

