#include <stdint.h>
#include <cassert>
#include <cstdio>
#include "ThorPas1Boot.h"
struct Ops {
    unsigned next=0,stop=0,commands=0,writes=0,callbacks=0;
    bool pass(){return next++!=stop;}
    bool inputs(){return pass();}
    bool metadata(){return pass();}
    bool prepare(){return pass();}
    bool on(){return pass();}
    bool rails(){return pass();}
    bool cold(){return pass();}
    bool init(){++commands;return pass();}
    bool setup(){++commands;return pass();}
    bool load(){++writes;return pass();}
    bool auth(){++commands;return pass();}
    bool ready(){return pass();}
    void notify(){++callbacks;}
};
int main(){
    for(unsigned n=0;n<=12;++n) {
        Ops o{};o.stop=n;
        assert(unsigned(ThorPas1::start(o))==n);
        assert(o.next==(n==12?12:n+1) && o.callbacks==(n==12));
        assert(o.writes==(n>=8));
        assert(o.commands==unsigned(n>=6)+unsigned(n>=7)+unsigned(n>=10));
    }
    std::puts("PASS all 12 stop points plus READY: strict ordering, no retry, second cold check, no auth after rejected segments");
}
