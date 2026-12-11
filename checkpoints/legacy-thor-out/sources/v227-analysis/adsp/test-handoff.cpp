#include "QcomSmem.h"
#include "QcomSmp2p.h"
#include <array>
#include <cassert>
#include <cstdio>
static std::array<uint32_t,0x22000/4> mem;
static QcomSmem s{reinterpret_cast<uint8_t *>(mem.data()),sizeof mem};
static QcomSmemPartition p{0x1000,0x18000,32,0,2};
static void setup() {
    mem={}; auto toc=mem.data()+(s.size-0x1000)/4;
    toc[0]=0x434f5424;toc[1]=1;toc[2]=1;
    uint32_t *row=toc+8;row[0]=p.offset;row[1]=p.size;row[3]=2u<<16;row[4]=32;
    uint32_t *part=mem.data()+p.offset/4;
    part[0]=0x54525024;part[1]=2u<<16;part[2]=p.size;part[3]=32;part[4]=p.size;
}
#include <algorithm>
constexpr uint16_t ids[]={429,478,479,443,480};
constexpr uint32_t lens[]={QCOM_SMP2P_ITEM_BYTES,32,0x4000,64,0x4000};
int main() {
    setup(); QcomAdspColdOwner reference{};
    assert(qcom_smem_adsp_prepare_cold(&s,&reference)==0);
    auto canonical=mem;
    auto prime=[&](unsigned mask,std::array<uint32_t,5>&pos) {
        setup(); pos={};
        for (int i=4;i>=0;--i) if (mask & (1u<<i)) {
            uint32_t len=0;
            assert(qcom_smem_alloc(&s,&p,ids[i],lens[i])==0);
            assert(!qcom_smem_find_stable(&s,&p,ids[i],&pos[i],&len) && len==lens[i]);
            if (i<3)
                std::copy_n(canonical.begin()+reference.items[i]/4,lens[i]/4,mem.begin()+pos[i]/4);
        }
    };
    unsigned cases=0;
    for(unsigned mask=0;mask<32;++mask) {
        std::array<uint32_t,5> pos;prime(mask,pos); auto before=mem;
        QcomAdspColdOwner owner{};const int rc=qcom_smem_adsp_prepare_cold(&s,&owner);
        assert(owner.present==mask);
        if (mask&24) { assert(rc==-5 && owner.blocker==((mask&8)?443:480) && before==mem); }
        else {
            assert(rc==0 && !owner.blocker && !qcom_smem_adsp_edge_state(&s,&owner));
            if (mask==7) assert(before==mem);
            for(unsigned i=0;i<3;++i) if (mask&(1u<<i)) {
                assert(owner.items[i]==pos[i]);
                assert(std::equal(before.begin()+pos[i]/4,before.begin()+(pos[i]+lens[i])/4,mem.begin()+pos[i]/4));
            }
        }
        cases++;
    }
    for(unsigned slot=0;slot<3;slot++) {
        std::array<uint32_t,5> pos;prime(1u<<slot,pos);auto plain=mem;
        for(unsigned off=0;off<lens[slot];off+=4) {
            mem=plain;mem[(pos[slot]+off)/4]^=0x40000000;auto reject=mem;QcomAdspColdOwner bad{};
            assert(qcom_smem_adsp_prepare_cold(&s,&bad)==-5);
            assert(!bad.part && bad.blocker==ids[slot] && reject==mem);
            cases++;
        }
    }
    printf("%u cold layout tests passed, including all 32 present masks and contamination in every inherited AP word\n",cases);
}
