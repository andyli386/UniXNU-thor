#include <CommonCrypto/CommonDigest.h>
#include <cassert>
#include <initializer_list>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sys/mman.h>
#include <unistd.h>
#include "ModemFirmwareBounds.h"
#include "ModemFirmwareFat.h"
uint32_t le32(const uint8_t *p) { return ThorModemFat::read32(p); }
#include "ModemFirmwareMetadata.h"
#include "ThorModemSlot.h"
#include "ThorModemFirmwareLoad.h"
#define SHA384_CTX CC_SHA512_CTX
#define SHA384_DIGEST_LENGTH CC_SHA384_DIGEST_LENGTH
#define SHA384_Init CC_SHA384_Init
#define SHA384_Update CC_SHA384_Update
#define SHA384_Final CC_SHA384_Final
#define SHA256_CTX CC_SHA256_CTX
#define SHA256_Init CC_SHA256_Init
#define SHA256_Update CC_SHA256_Update
#define SHA256_Final CC_SHA256_Final
#define IOLog printf
constexpr int kIOReturnSuccess=0, NSEC_PER_SEC=1000000000;
const uint32_t block=4096;
uint64_t now=1;
unsigned commands=0, blocks=0, yields=0, failAt=0, largest=0;
uint8_t *image=nullptr;
uint64_t mach_absolute_time() { return now; }
void IOSleep(unsigned ms) { assert(ms==1); ++yields; }
void clock_interval_to_deadline(unsigned, unsigned, uint64_t *v) { *v=999; }
int hostRead4k(unsigned lun,uint64_t lba,unsigned num,void *dst) {
    assert(lun==4 && lba>=kModemFirmwareSlotStart[0] && num && num<=4);
    uint64_t offset=(lba-kModemFirmwareSlotStart[0])*block;
    assert(offset+num*block<=kModemFirmwareSlotBytes);
    ++commands; blocks+=num; if(num>largest)largest=num;
    if (commands==failAt) return -1;
    memcpy(dst,image+offset,num*block);return 0;
}
#include "probe.inc"

static CC_SHA256_CTX hash;
static uint64_t previousEnd=0, bytesWritten=0, runs=0;
static bool sink(void*,uint64_t at,const uint8_t *data,uint32_t count) {
    static uint8_t zeros[65536];
    assert(count && count<=sizeof(zeros) && at<=kThorModemEnd-kThorModemBase-count);
    if (at!=previousEnd || !bytesWritten) { CC_SHA256_Update(&hash,&at,sizeof(at)); ++runs; }
    CC_SHA256_Update(&hash,data?data:zeros,count);
    bytesWritten+=count; previousEnd=at+count; return true;
}
int main(int argc,char **argv) {
    assert(argc==3);
    int fd=open(argv[1],O_RDONLY); assert(fd>=0);
    image=(uint8_t*)mmap(nullptr,kModemFirmwareSlotBytes,PROT_READ|PROT_WRITE,MAP_PRIVATE,fd,0);
    assert(image!=MAP_FAILED); close(fd);
    ModemFirmwareProbe probe{};
#ifdef BATCHED
    auto reset=[&] {modemFirmwareResetReads(probe);};
#else
    auto reset=[&] {probe.reads=0;probe.cachedBlock=UINT64_MAX;};
#endif
    probe.slot=0;probe.deadline=0;probe.readBudget=96;reset();
    ThorModemFat::Volume v{};assert(!modemFirmwareOpen(probe,v));modemFirmwarePayloadSamples(probe,v);assert(probe.reads<=probe.readBudget);
    reset(); probe.readBudget=100000;
    const char *mode=argv[2];
    auto setEntry=[&](uint64_t fat,uint16_t c,uint16_t val){
        auto *entry=image+fat+c*2;entry[0]=val;entry[1]=val>>8;
    };
    auto setBoth=[&](uint16_t c,uint16_t val){
        setEntry(v.fatOffset,c,val);setEntry(v.fatOffset+v.fatBytes,c,val);
    };
    const uint16_t first=probe.metadata.pieceCluster[2]; assert(first>=2);
    if(!strcmp(mode,"mirror")) setEntry(v.fatOffset+v.fatBytes,first,1);
    if(!strcmp(mode,"short")) setBoth(first,0xffff);
    if(!strcmp(mode,"cycle")) setBoth(first,first);
    if(!strcmp(mode,"long") || !strcmp(mode,"fragmented")){
        uint16_t second=0;assert(v.next(first,second) && v.valid(second));
        uint16_t third=0;assert(v.next(second,third));
        uint16_t spare=0;
        for(unsigned c=v.clusters+1;c>2;--c){
            if(v.valid(c) && ThorModemFat::read16(image+v.fatOffset+c*2)==0 &&
               ThorModemFat::read16(image+v.fatOffset+v.fatBytes+c*2)==0) {spare=c;break;}
        }
        assert(spare && spare!=second && spare!=first+1);
        if(!strcmp(mode,"fragmented")){
            memcpy(image+v.clusterOffset(spare),image+v.clusterOffset(second),v.clusterBytes);
            memset(image+v.clusterOffset(second),0xa5,v.clusterBytes);
            setBoth(first,spare);setBoth(spare,third);setBoth(second,0);
        } else {
            uint16_t c=first,n=0;unsigned visited=0;
            while(v.next(c,n) && v.valid(n)){c=n;assert(++visited<=v.clusters);}
            assert(n>=0xfff8);setBoth(c,spare);setBoth(spare,0xffff);
        }
    }
    if(!strcmp(mode,"digest")) image[v.clusterOffset(probe.metadata.pieceCluster[2])]^=0x23;
    if(!strcmp(mode,"boundaries")) {
        uint8_t data[16384]; reset(); probe.readBudget=999;
        const unsigned sizes[]={1,2,37,4095,4096,
#ifdef BATCHED
        4097,8192,12288,16384,
#endif
        };
        for (unsigned size:sizes) for(unsigned delta: {0U,1U,511U,4095U}) {
            uint64_t where=block*500+delta; assert(modemFirmwareSlotRead(&probe,where,data,size));
            assert(!memcmp(image+where,data,size));
        }
        assert(!modemFirmwareSlotRead(&probe,kModemFirmwareSlotBytes-1,data,2));
        assert(!modemFirmwareSlotRead(&probe,UINT64_MAX,data,2));
        reset();probe.readBudget=0;assert(!modemFirmwareSlotRead(&probe,0,data,4096));
        reset();probe.readBudget=999; probe.deadline=now;assert(!modemFirmwareSlotRead(&probe,0,data,4096));
        printf("boundary, budget, deadline tests passed\n");return 0;
    }
    commands=blocks=yields=largest=0;
    if(!strcmp(mode,"io")) failAt=250;
    ModemFirmwareLoadCounts counts{};
    CC_SHA256_Init(&hash);
    const char *err=modemFirmwareTransfer(probe,counts,sink,nullptr);
    if(strcmp(mode,"normal") && strcmp(mode,"fragmented")) {assert(err);printf("%s rejected with %s\n",mode,err);return 0;}
    assert(!err && counts.loads==30 && counts.pieces==27 && counts.bytes==109060028);
    assert(bytesWritten==counts.bytes+counts.zeroBytes);
    uint8_t digest[32];CC_SHA256_Final(digest,&hash);
    printf("writes=");for(auto b:digest)printf("%02x",b);
    printf(" runs=%llu file=%u zero=%llu commands=%u blocks=%u largest=%u yields=%u\n",
           runs,counts.bytes,counts.zeroBytes,commands,blocks,largest,yields);
}
