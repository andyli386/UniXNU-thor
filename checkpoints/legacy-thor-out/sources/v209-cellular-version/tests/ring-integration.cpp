// Exercise the compiled SMEM lookup, using the identities that were present
// in the physical v208 log. Contents and allocation order here are fixtures.
#include "ThorMssVersion.h"
#include <cassert>
#include <cstdio>
#include <vector>
using namespace ThorMssVersion;
constexpr uint32_t N=0x200000,P=0xdf000,S=507904,TOC=N-4096;
struct MappedPort {
    std::vector<uint32_t> words=std::vector<uint32_t>(N/4);
    QcomSmem smem{reinterpret_cast<volatile uint8_t *>(words.data()),N};
    unsigned kicks=0;
    uint32_t read(uint32_t at){return qcom_smem_read32(&smem,at);}
    void write(uint32_t at,uint32_t v){qcom_smem_write32(&smem,at,v);}
    void beforePublish(){} void beforeConsume(){} void kick(){++kicks;}
    bool inTime(){return true;} bool live(){return true;}
    int snapshot(QcomMssGlinkSample &s){return qcom_smem_mss_glink_snapshot(&smem,&s);}
    MappedPort(){
        write(TOC,0x434f5424);write(TOC+4,1);write(TOC+8,1);write(TOC+32,P);write(TOC+36,S);
        write(TOC+44,1u<<16);write(TOC+48,8);write(P,0x54525024);write(P+4,1u<<16);
        write(P+8,S);write(P+12,32);write(P+16,S);
    }
    uint32_t append(uint16_t id,uint32_t bytes){
        const uint32_t at=P+read(P+12);
        write(at,(uint32_t(id)<<16)|0xa5a5);write(at+4,bytes);write(P+12,at+16+bytes-P);
        return at+16;
    }
};
int main(){
    MappedPort p; Session s;
    auto d=p.append(478,32);auto tx=p.append(479,16384);
    assert(!p.snapshot(s.cold)&&coldOk(s.cold)&&s.cold.desc_offset==0xdf030&&s.cold.tx_offset==tx);
    const uint32_t observedRx=0xe31d8,now=P+p.read(P+12);
    assert(observedRx>now+32);p.append(17,observedRx-now-32);
    auto rx=p.append(480,16384);assert(rx==observedRx);
    p.write(rx,0x10000);p.write(rx+4,7);p.write(d+12,8);
    auto old=p.words;
    assert(step(s,p)==State::Wait&&step(s,p)==State::Wait);
    assert(p.kicks==2&&p.read(d)==0&&p.read(d+12)==8);
    assert(p.read(d+4)==16&&p.read(d+8)==8&&p.read(tx)==0x10000&&p.read(tx+8)==0x10001);
    for(unsigned i=0;i<p.words.size();++i){
        unsigned o=i*4;
        if(o!=d+4&&o!=d+8&&o!=tx&&o!=tx+8)assert(p.words[i]==old[i]);
    }
    p.write(rx+8,0x10001);p.write(rx+12,0);p.write(d+12,16);p.write(d,16);
    assert(step(s,p)==State::Wait&&step(s,p)==State::Agreed);
    assert(p.kicks==2&&p.read(d+8)==16&&p.read(rx+4)==7);
    puts("PASS real SMEM lookup + actual private descriptor/RX locations + synthetic peer response; exact ownership of all changed bytes");
}
