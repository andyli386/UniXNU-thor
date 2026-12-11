#include <cassert>
#include <cstdio>
#include "ThorAdspProxy.h"
int main(){
    for(unsigned priorA=0;priorA<7;++priorA) for(unsigned priorB=0;priorB<7;++priorB)
    for(unsigned newOther=0;newOther<7;++newOther){
        ThorAdspProxy v{{{1,4,6},{2,5,6}}};
        unsigned reg[]={0,priorA,priorB};
        auto read=[&](unsigned addr,unsigned &value){value=reg[addr];return true;};
        auto write=[&](unsigned addr,unsigned value){reg[addr]=value;return true;};
        assert(v.acquire(read,write));
        assert(reg[1]==(priorA<4?4:priorA) && reg[2]==(priorB<5?5:priorB));
        assert(v.client(1,newOther,[&](unsigned level){return write(1,level);}));
        assert(reg[1]==(newOther<4?4:newOther));
        assert(v.release(read,write) && reg[1]==newOther && reg[2]==priorB);
    }
    for(unsigned fail=0;fail<7;++fail) {
        ThorAdspProxy v{{{1,5,7},{2,5,7}}};unsigned reg[]={0,2,3},calls=0;
        auto read=[&](unsigned i,unsigned &x){if(fail==calls++)return false;x=reg[i];return true;};
        auto write=[&](unsigned i,unsigned x){reg[i]=x;return fail!=calls++;};
        const bool acquired=v.acquire(read,write);
        assert(acquired==(fail>=4));
        if(fail<4){assert(v.release(read,write));assert(reg[1]==2 && reg[2]==3);}
    }
    ThorAdspProxy v{{{1,5,7},{2,5,7}}};unsigned val[]={0,3,2};
    auto r=[&](unsigned i,unsigned &x){x=val[i];return true;};
    auto w=[&](unsigned i,unsigned x){val[i]=x;return true;};
    assert(v.acquire(r,w));val[2]=7;assert(!v.release(r,w));assert(val[2]==7 && val[1]==3);
    std::puts("PASS 343 two-rail baseline/concurrent-client permutations, partial write ACK, malformed/failing read, foreign change");
}
