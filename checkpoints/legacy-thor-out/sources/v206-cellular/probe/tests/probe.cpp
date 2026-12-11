#include "ThorPasProbe.h"
#include <cassert>
#include <cstdio>
#include <string>
struct Peer {
    unsigned bits;
    std::string log;
    bool authenticate() {log+='A';return bits&1;}
    bool observeReady(){log+='R';return bits&32;}
    bool requestStop(){log+='S';return bits&2;}
    void waitStopAck(){log+='W';}
    bool clearStop(){log+='C';return bits&4;}
    bool shutdown(){log+='H';return bits&8;}
    bool loadOff(){log+='F';return bits&16;}
};
int main(){
    for(unsigned n=0;n<64;n++){
        ThorPasProbe::Admission a{bool(n&1),bool(n&2),bool(n&4),bool(n&8),bool(n&16),bool(n&32)};
        assert(a.allowed()==(n==63));
    }
    using E=ThorPasProbe::End;
    for(unsigned n=0;n<64;n++){
        Peer p{n,{}};
        E e=ThorPasProbe::run(p);
        std::string s="A";
        if(!(n&1))assert(e==E::AuthUnknown);
        else{
            s+="R"; if(n&32){s+="S";if(n&2)s+="WC";} s+="H";
            if(!(n&8))assert(e==E::ShutdownUnknown);
            else{s+="F";if(!(n&16))assert(e==E::OffUnknown);
                else if((n&32)&&(n&2)&&!(n&4))assert(e==E::StopBitUnconfirmed);else assert(e==E::Stopped);}
        }
        assert(p.log==s);
    }
    puts("PASS 64 admission and 64 owner/ready/stop/shutdown/teardown permutations");
}
