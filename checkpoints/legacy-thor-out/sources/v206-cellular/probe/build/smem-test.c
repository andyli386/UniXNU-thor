#include "QcomSmem.h"
#include "QcomSmp2p.h"
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
enum { N=0x200000, T=N-4096, P=0x4000, S=0x28000, E=P+32, A=344, END=32+16+A };
static uint32_t ram[N/4], saved[N/4];
static QcomSmem smem={(volatile uint8_t *)ram,N};
static void wr(uint32_t o,uint32_t v) {ram[o/4]=v;}
static void setup(void) {
    memset(ram,0,sizeof(ram));
    wr(T,0x434f5424);wr(T+4,1);wr(T+8,1);
    wr(T+32,P);wr(T+36,S);wr(T+44,1u<<16);wr(T+48,8);
    wr(P,0x54525024);wr(P+4,1u<<16);wr(P+8,S);wr(P+12,32);wr(P+16,S);
    memset((char *)ram+E,0x22,S-32);
}
static void refused(int expected) {
    memcpy(saved,ram,sizeof(ram));
    assert(qcom_smem_mss_publish_stop(&smem)==expected);
    assert(!memcmp(saved,ram,sizeof(ram)));
}
int main(void) {
    setup();memcpy(saved,ram,sizeof(ram));assert(!qcom_smem_mss_publish_stop(&smem));
    uint32_t stop=9,ready=9,at,len;
    QcomSmemPartition part;
    assert(!qcom_smem_partition(&smem,0,1,&part));
    assert(!qcom_smem_find(&smem,&part,428,&at,&len) && len==QCOM_SMP2P_ITEM_BYTES && at==E+16);
    assert(!qcom_smem_mss_host_stop(&smem,&stop) && !stop);
    assert(qcom_smem_mss_ready(&smem,&ready)==QcomSmemMissing);
    assert(ram[(P+12)/4]==END);
    for (unsigned o=0;o<N;o+=4)
        if (o!=P+12 && (o<E || o>=P+END)) assert(ram[o/4]==saved[o/4]);
    assert(ram[(at+4)/4]==1 && !ram[(at+16)/4] && ram[(at+12)/4]==0x10010);
    assert(!strcmp((const char *)ram+at+20,"master-kernel"));
    for (unsigned o=at+36;o<at+A;o+=4) assert(!ram[o/4]);
    uint32_t where=0; assert(!qcom_smem_mss_owned_stop(&smem,&where,-1) && where==at+36);
    wr(where,0xf6f6); memcpy(saved,ram,sizeof(ram));
    uint32_t bad=where+4; assert(qcom_smem_mss_owned_stop(&smem,&bad,1)==QcomSmemInvalidSignal);
    assert(qcom_smem_mss_owned_stop(&smem,&where,0)==QcomSmemInvalidSignal);
    assert(!memcmp(saved,ram,sizeof(ram)));
    assert(!qcom_smem_mss_owned_stop(&smem,&where,1) && ram[where/4]==0xf6f7);
    assert(qcom_smem_mss_owned_stop(&smem,&where,1)==QcomSmemInvalidSignal);
    assert(!qcom_smem_mss_owned_stop(&smem,&where,0) && !memcmp(saved,ram,sizeof(ram)));
    refused(QcomSmemExists);wr(at+36,1);refused(QcomSmemExists);
    setup();wr(T+8,2);wr(T+80,P+0x1000);wr(T+84,S);refused(QcomSmemBadPartition);
    setup();wr(T+8,2);wr(T+80,P);wr(T+84,S);refused(QcomSmemBadPartition);
    setup();wr(T+8,2);wr(T+80,P+S);wr(T+84,S);wr(T+92,1);refused(QcomSmemBadPartition);
    setup();wr(T,0);refused(QcomSmemNoTable);
    setup();wr(P+12,33);refused(QcomSmemCorrupt);
    setup();wr(P+16,END-8);wr(P+8,END-8);wr(T+36,END-8);refused(QcomSmemNoSpace);
    setup();wr(P+16,S-24);wr(P+S-16,0);refused(QcomSmemCorrupt);
    setup();wr(P+12,48+40);wr(E,(435u<<16)|0xa5a5);wr(E+4,40);wr(E+8,0);wr(E+16,0);wr(E+20,0);
    refused(QcomSmemUnpublished);
    setup();wr(P+12,32+16);wr(E,0);refused(QcomSmemCorrupt);
    puts("PASS creation, publication bounds, v1 STOP=0, no fabricated READY/SSR, preserved active STOP, duplicate/overlap detection, bad/short tables and concurrent inbound rejection");
}
