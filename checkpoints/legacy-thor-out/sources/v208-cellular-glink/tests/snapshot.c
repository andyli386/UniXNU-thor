#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "QcomSmem.h"
enum { N=0x10000, T=N-0x1000, P=0x1000, S=0x3000 };
static uint32_t ram[N/4], mirror[N/4];
static QcomSmem smem={(volatile uint8_t *)ram,N};
static void wr(unsigned at,uint32_t v) {ram[at/4]=v;}
static void init(void) {
    memset(ram,0,sizeof(ram));wr(T,0x434f5424);wr(T+4,1);wr(T+8,1);wr(T+32,P);wr(T+36,S);
    wr(T+44,1u<<16);wr(T+48,8);wr(P,0x54525024);wr(P+4,1u<<16);wr(P+8,S);wr(P+12,32);wr(P+16,S);
}
static unsigned add(unsigned id,unsigned len) {
    unsigned end=ram[(P+12)/4];wr(P+end,(id<<16)|0xa5a5);wr(P+end+4,len);
    wr(P+12,end+16+len);return P+end+16;
}
static QcomMssGlinkSample check(int rc) {
    QcomMssGlinkSample s;memcpy(mirror,ram,sizeof ram);
    assert(qcom_smem_mss_glink_snapshot(&smem,&s)==rc);assert(!memcmp(mirror,ram,sizeof ram));return s;
}
int main(void){
    init();assert(check(0).present==0);unsigned r=add(480,64);QcomMssGlinkSample s=check(0);
    assert(s.present==4&&!s.version_seen);
    unsigned d=add(478,32);add(479,64);s=check(0);assert(s.present==7&&!s.version_seen);
    wr(d+8,56);wr(d+12,16);wr(r+56,1u<<16);wr(r+60,5);wr(r,17u<<16|2);wr(r+4,7);
    wr(r+8,0x52435049);wr(r+12,0xff005254);s=check(0);
    assert(s.version_seen&&s.version==1&&s.features==5&&s.remote_cid==17&&s.ipcrtr_open_request);
    assert(s.part_offset==P && s.part_size==S && s.desc_offset==d && s.rx_offset==r);
    wr(d+12,8);assert(!check(0).ipcrtr_open_request);
    wr(d+12,16);wr(r+4,8);assert(!check(0).ipcrtr_open_request);
    wr(r+4,7);wr(r+12,0x00015254);assert(!check(0).ipcrtr_open_request);
    wr(r+12,0x5254);wr(r+56,9);s=check(0);assert(!s.ipcrtr_open_request&&!s.version_seen);
    wr(r+56,0);assert(!check(0).version_seen&&!check(0).ipcrtr_open_request);
    wr(d+12,64);check(QcomSmemCorrupt);wr(d+12,10);check(QcomSmemCorrupt);
    init();add(478,16);check(QcomSmemCorrupt);
    init();wr(P+4,2u<<16);check(QcomSmemBadPartition);
    init();wr(T+44,2u<<16);check(QcomSmemNoPartition);
    init();wr(P+12,48);check(QcomSmemCorrupt);
    init();unsigned high=P+S-16;wr(high,(480u<<16)|0xa5a5);wr(high+4,64);wr(P+16,S-80);
    s=check(0);assert(s.present==4&&s.size[2]==64);
    puts("PASS independent missing/present, private-host only, cached item, wrap, RX VERSION/IPCRTR, short/malformed frames, no payload search, byte-identical SMEM for every sample");
}
