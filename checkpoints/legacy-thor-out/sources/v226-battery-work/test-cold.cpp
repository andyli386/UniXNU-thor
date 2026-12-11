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
int main() {
    QcomAdspColdOwner own{};
    for(uint16_t old:{429,443,478,479,480}) {
        setup(); assert(qcom_smem_alloc(&s,&p,old,64)==0);
        auto saved=mem;
        assert(qcom_smem_adsp_prepare_cold(&s,&own)==QcomSmemExists); assert(!own.part && mem==saved);
    }
    setup(); mem[p.offset/4+2]=mem[p.offset/4+4]=0x4000;
    mem[(s.size-0x1000)/4+9]=0x4000;
    auto saved=mem;assert(qcom_smem_adsp_prepare_cold(&s,&own)==QcomSmemNoSpace && saved==mem);
    setup(); assert(qcom_smem_adsp_prepare_cold(&s,&own)==0); assert(own.part==p.offset);
    assert(qcom_smem_adsp_edge_state(&s,&own)==0);
    auto original=own; ++own.items[1]; assert(qcom_smem_adsp_edge_state(&s,&own)==2);own=original;
    assert(qcom_smem_alloc(&s,&p,443,QCOM_SMP2P_ITEM_BYTES)==0);
    uint32_t at,len;assert(!qcom_smem_find_stable(&s,&p,443,&at,&len));
    assert(qcom_smem_adsp_edge_state(&s,&own)<0);
    QcomSmp2p peer{};qcom_smp2p_init_out(&peer,mem.data()+at/4,2,0);
    int ix=qcom_smp2p_add_entry(&peer,"slave-kernel");assert(ix>=0);
    assert(qcom_smem_adsp_edge_state(&s,&own)<0);
    assert(qcom_smp2p_update(&peer,ix,0xff,2));
    assert(qcom_smem_adsp_edge_state(&s,&own)==1);
    assert(!qcom_smem_adsp_handover(&s,&own));
    assert(qcom_smp2p_update(&peer,ix,0xff,4));
    assert(qcom_smem_adsp_handover(&s,&own) && qcom_smem_adsp_edge_state(&s,&own)<0);
    for(unsigned bad:{1u,8u,128u}) {
        qcom_smp2p_update(&peer,ix,0xff,6|bad);
        assert(!qcom_smem_adsp_handover(&s,&own));
        assert(qcom_smem_adsp_edge_state(&s,&own)==2);
    }
    qcom_smp2p_update(&peer,ix,0xff,2);
    mem[(own.items[0]+36)/4]=1; assert(qcom_smem_adsp_edge_state(&s,&own)==2);
    setup(); own={};auto toc=mem.data()+(s.size-0x1000)/4;toc[2]=2;
    uint32_t *row=toc+8+12;row[0]=p.offset+0x1000;row[1]=0x2000;row[3]=1u<<16;row[4]=32;
    saved=mem; assert(qcom_smem_adsp_prepare_cold(&s,&own)==QcomSmemBadPartition && saved==mem);
    puts("passed: cold-only single commit, five prior owners rejected byte-for-byte, space/overlap/STOP/fatal, late READY");
}
