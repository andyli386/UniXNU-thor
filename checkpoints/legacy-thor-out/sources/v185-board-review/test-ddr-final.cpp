#include <array>
#include <cassert>
#include <cstring>
#include <string>
#include <vector>
#include "../../thor-v185-commits/PongPower/ThorModemDdrStats.h"

int main() {
    using Words = std::array<uint32_t, 256>;
    constexpr unsigned box=0x128/4;
    Words r{};
    auto open = [&]() {
        r.fill(0); r[0]=0x4d41494c; r[1]=1; r[13]=0x2d8; r[14]=0x128;
        for (unsigned i=3;i<=6;i++) r[i]=0xffff;
        for (unsigned i=9;i<=12;i++) r[i]=0xffff;
    };
    auto read = [&](unsigned i){return r.at(i);};
    std::vector<unsigned> writes;
    auto write=[&](unsigned i,uint32_t v){writes.push_back(i);r.at(i)=v;};
    auto stop=[](){return false;};
    unsigned kicks=0;
    auto noAck=[&](){++kicks;};
    auto ack=[&](){
        assert(r[box]==36 && writes.back()==box);
        const char *s=reinterpret_cast<const char*>(&r[box+1]);
        assert(!std::strcmp(s,"{class: ddr, res: drvs_ddr_votes}"));
        assert(s[33]==0 && s[34]==0 && s[35]==0);
        assert(r[box+10]==0xdeadbeef);
        ++kicks;r[box]=0;
    };
    open();r[box+10]=0xdeadbeef;
    assert(!thorDdrRequest(read,write,ack,stop) && kicks==1 && writes.size()==10);
    open();writes.clear();r[box]=100;
    assert(std::string(thorDdrRequest(read,write,noAck,stop))=="mailbox-busy"&&writes.empty());
    open();r[12]=0xdead;
    assert(std::string(thorDdrRequest(read,write,noAck,stop))=="channel-unavailable"&&writes.empty());
    open();r[14]=0x7d8;
    assert(std::string(thorDdrRequest(read,write,noAck,stop))=="channel-unavailable"&&writes.empty());
    open();
    assert(std::string(thorDdrRequest(read,write,noAck,stop))=="ack-timeout"&&r[box]==36);
    const auto count=writes.size();
    assert(std::string(thorDdrRequest(read,write,noAck,stop))=="mailbox-busy"&&writes.size()==count);
    open();
    assert(std::string(thorDdrRequest(read,write,[&](){r[11]=0;},stop))=="channel-changed"&&r[box]==36);
    open();
    assert(std::string(thorDdrRequest(read,write,[&](){r[box]=64;},stop))=="mailbox-changed"&&r[box]==64);

    std::array<uint32_t,1024> page{};
    constexpr unsigned offset=0x180, modes=12, start=offset/4+2+modes*4;
    page[7]=offset;page[offset/4]=0xa1157a75;page[offset/4+1]=modes;
    page[start]=kThorDdrInvalid;page[start+1]=kThorDdrAbsent;page[start+17]=0x123456;
    auto rd=[&](unsigned i){return page.at(i);};
    ThorDdrVotes out{};
    assert(!thorDdrVotes(rd,out)&&out.modes==modes&&out.rows[17]==0x123456&&
           out.rows[0]==kThorDdrInvalid&&out.rows[1]==kThorDdrAbsent);
    page[7]=kThorDdrPageBase|offset;assert(!thorDdrVotes(rd,out)&&out.offset==offset);
    page[7]=0xffffffff;assert(std::string(thorDdrVotes(rd,out))=="offset-unavailable");
    page[7]=0x183;assert(std::string(thorDdrVotes(rd,out))=="offset-unavailable");
    page[7]=0x4;assert(std::string(thorDdrVotes(rd,out))=="offset-unavailable");
    page[7]=4096-80;page[page[7]/4]=0xa1157a75;page[page[7]/4+1]=1;
    assert(std::string(thorDdrVotes(rd,out))=="bad-stats-count");
    page[7]=offset;page[offset/4+1]=21;assert(std::string(thorDdrVotes(rd,out))=="bad-stats-count");
    page[offset/4+1]=0;assert(std::string(thorDdrVotes(rd,out))=="bad-stats-count");
    page[offset/4+1]=modes;page[offset/4]=0;assert(std::string(thorDdrVotes(rd,out))=="bad-stats-magic");
    page[offset/4]=0xa1157a75;
    int reads=0;
    auto moving=[&](unsigned i){ if(i==start&&++reads==2)return uint32_t(337);return page.at(i); };
    assert(std::string(thorDdrVotes(moving,out))=="unstable-votes");
    reads=0;
    auto relocate=[&](unsigned i){ if(i==7&&++reads==2)return uint32_t(0x400);return page.at(i); };
    assert(std::string(thorDdrVotes(relocate,out))=="stats-layout-changed");
}
