#include <cstdio>
#include <cassert>
#include <cstring>
#include <vector>
#include "ThorModemIcc.h"
int main(int argc,char **argv) {
    assert(argc==2);
    std::vector<uint8_t> db(kThorCmdDbBytes);
    FILE *f=fopen(argv[1],"rb");assert(f);assert(fread(db.data(),db.size(),1,f)==1);assert(fclose(f)==0);
    ThorModemBcmPaths paths{};
    assert(thorModemReadBcmPaths(db.data(),db.size(),paths)==kThorCmdOk);
    ThorIccPlan plan{};
    assert(thorIccPlan(paths,kThorRprocDdrMask,plan));
    assert(plan.count==2 && plan.commitSlots==3);
    assert(plan.commands[0].address==0x50000 && plan.commands[0].data==0x60003fff);
    assert(plan.commands[1].address==0x50058 && plan.commands[1].data==0x60000008);
    assert(thorIccPlan(paths,kThorCryptoDdrMask,plan));
    assert(plan.count==6 && plan.commitSlots==0x3b);
    const uint32_t addresses[]={0x50000,0x50004,0x5001c,0x50010,0x5003c,0x50058};
    const uint32_t words[]={0x60003fff,0x60003fff,0x20003fff,0x60003fff,0x60003fff,0x60000008};
    for(unsigned i=0;i<6;i++) {assert(plan.commands[i].address==addresses[i]);assert(plan.commands[i].data==words[i]);}
    assert(!thorIccPlan(paths,5,plan) && !plan.count);
    auto bad=paths;bad.present=3;assert(!thorIccPlan(bad,0x3f,plan));assert(thorIccPlan(bad,3,plan));
    bad=paths;bad.resources[3].address=bad.resources[1].address;assert(!thorIccPlan(bad,0x3f,plan));
    bad=paths;bad.resources[1].address+=2;assert(!thorIccPlan(bad,3,plan));
    bad=paths;bad.resources[4].unit=0;assert(!thorIccPlan(bad,0x3f,plan));
    bad=paths;bad.resources[0].vcd=0;assert(thorIccPlan(bad,3,plan)&&plan.commitSlots==2);
    bad=paths;bad.resources[1].width=1;bad.resources[1].unit=UINT32_MAX;assert(thorIccPlan(bad,3,plan));
    assert(plan.commands[0].data==(0x60000000|249));
    printf("PASS real six BCM records, vendor RPROC/CRYPTO peak and ACV, sub-saturation arithmetic, VCD grouping including SN3/SN0, resource loss and invalid maps\n");
}
