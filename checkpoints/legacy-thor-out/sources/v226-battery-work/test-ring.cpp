// Native tests of AP-private SMEM directory ownership and allocator readback.
#include "QcomSmem.h"
#include <array>
#include <cassert>
#include <cstdio>
static std::array<uint32_t,0x10000/4> mem{};
int main() {
    QcomSmem s{reinterpret_cast<uint8_t *>(mem.data()),0x10000};
    QcomSmemPartition p{0x1000,0x6000,32,0,2};
    uint32_t *part = mem.data()+p.offset/4;
    part[3]=32;part[4]=p.size;
    uint32_t at=23,len=37;
    assert(qcom_smem_find_stable(&s,&p,479,&at,&len)==QcomSmemMissing);
    assert(at==23 && len==37);
    assert(qcom_smem_alloc(&s,&p,479,0x4000)==0);
    assert(qcom_smem_find_stable(&s,&p,479,&at,&len)==0 && len==0x4000 && at==p.offset+48);
    assert(qcom_smem_alloc(&s,&p,479,0x4000)==QcomSmemExists);
    part[3]=0xf000;
    assert(qcom_smem_find_stable(&s,&p,479,&at,&len)==QcomSmemCorrupt);
    part[3]=32+16+0x4000;
    part[8]=0;
    assert(qcom_smem_find_stable(&s,&p,479,&at,&len)==QcomSmemCorrupt);
    p.offset=0xffff;
    assert(qcom_smem_find_stable(&s,&p,479,&at,&len)==QcomSmemBadPartition);
    puts("passed: absent, allocation, duplicate, out-of-bounds, corrupt directory");
}
