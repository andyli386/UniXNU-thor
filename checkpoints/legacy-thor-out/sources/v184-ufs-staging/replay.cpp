#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cstdarg>
#include <cerrno>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <CommonCrypto/CommonDigest.h>
#include "../v163-firmware-staging/root-gpt-primitives.h"
#include "../../thor-v184-commits/NativeUfs/ModemFirmwareBounds.h"

#define SHA256_CTX CC_SHA256_CTX
#define SHA256_Init CC_SHA256_Init
#define SHA256_Update CC_SHA256_Update
#define SHA256_Final CC_SHA256_Final
#define SHA384_CTX CC_SHA512_CTX
#define SHA384_DIGEST_LENGTH CC_SHA384_DIGEST_LENGTH
#define SHA384_Init CC_SHA384_Init
#define SHA384_Update CC_SHA384_Update
#define SHA384_Final CC_SHA384_Final

using thread_call_param_t = void *;
using thread_call_t = void *;
constexpr auto THREAD_CALL_PRIORITY_LOW = 0;
constexpr auto THREAD_CALL_OPTIONS_ONCE = 0;
constexpr uint64_t NSEC_PER_SEC = 1000000000;
constexpr auto kIOReturnSuccess = 0;
static int thread_call_free(thread_call_t) { return 1; }
static thread_call_t thread_call_allocate_with_options(void (*)(void*,void*),void*,int,int) {return nullptr;}
static void thread_call_enter_delayed(void*,uint64_t){}

static bool locked;
static uint64_t ticks, progressEachRead, corruptLba = UINT64_MAX;
static uint32_t readCount;
static uint32_t gWifiUfsReady = 1;
static std::array<uint8_t,34*4096> primary;
static std::array<uint8_t,33*4096> backup;
static std::array<uint8_t,3*4096> dma;
static const uint8_t *fat;
static char receipt[256];
static struct {
    int *lock;
    bool ready = true, poisoned = false, modemFirmwareGptVerified = false;
    uint8_t *virt = dma.data();
    uint64_t modemFirmwareBlocks = 0;
} gHost;
constexpr unsigned kDataOffset = 0;
static void IOLockLock(int*) {assert(!locked); locked=true;}
static void IOLockUnlock(int*) {assert(locked); locked=false;}
static void IOSleep(int) {assert(!locked);}
static uint64_t mach_absolute_time() {return ticks;}
static void clock_interval_to_deadline(uint32_t count,uint64_t units,uint64_t *out) {*out=ticks+count*units;}
static void *IOMallocData(size_t bytes) {return calloc(1,bytes);}
static void IOFreeData(void *value,size_t) {free(value);}
static void IOLog(const char *fmt,...)
{
    va_list args;
    va_start(args,fmt);
    vsnprintf(receipt,sizeof(receipt),fmt,args);
    va_end(args);
}
static uint32_t loadBe32(const uint8_t *bytes)
{
    return uint32_t(bytes[0])<<24 | uint32_t(bytes[1])<<16 | uint32_t(bytes[2])<<8 | uint32_t(bytes[3]);
}
static void putBe32(uint8_t *out,uint32_t value)
{
    for(unsigned i=0;i!=4;++i) out[i]=uint8_t(value>>(24-i*8));
}
static int hostScsi(uint8_t lun,const uint8_t*,size_t,bool read,unsigned bytes,unsigned,uint32_t*)
{
    assert(locked && lun==kModemFirmwareLun);
    if (read) {
        assert(bytes==8);
        putBe32(dma.data(), kModemFirmwareLunBlocks-1);
        putBe32(dma.data()+4,kModemFirmwareBlockBytes);
    }
    return 0;
}
static int hostRead4kLocked(uint8_t lun,uint64_t lba,uint32_t blocks)
{
    assert(locked && lun==kModemFirmwareLun && modemFirmwareReadAllowed(lba,blocks,gHost.modemFirmwareGptVerified));
    const uint8_t *source=nullptr;
    if(lba<34) source=primary.data()+lba*4096;
    else if(lba>=kModemFirmwareLunBlocks-33) source=backup.data()+(lba-(kModemFirmwareLunBlocks-33))*4096;
    else if(lba>=kModemFirmwareSlotStart[0] && lba<kModemFirmwareSlotStart[0]+kModemFirmwareSlotBlocks) {
        assert(blocks==1);
        source=fat+(lba-kModemFirmwareSlotStart[0])*4096;
    }
    assert(source);
    memcpy(dma.data(),source,blocks*4096);
    if(lba==corruptLba) dma[123]^=1;
    return 0;
}
static int hostRead4k(uint8_t lun,uint64_t lba,uint32_t blocks,void *out)
{
    assert(!locked);
    IOLockLock(gHost.lock);
    int err=hostRead4kLocked(lun,lba,blocks);
    memcpy(out,dma.data(),blocks*4096);
    ++readCount;
    ticks+=progressEachRead;
    IOLockUnlock(gHost.lock);
    return err;
}
struct IOMemoryMap { size_t bytes; size_t getLength() const { return bytes; } };
template<class T> struct OSSharedPtr {
    T *ptr = nullptr;
    T *operator->() const { return ptr; }
    explicit operator bool() const { return ptr != nullptr; }
};
static IOMemoryMap fakeMap{8192};
static std::array<uint32_t, 65536/4> reserved;
static uint64_t leased = 0xa1000000;
static unsigned leaseCount, mapCount;
static bool allowLease = true, allowMap = true;
static bool mockLease(unsigned kind,uint64_t bytes,uint64_t *base) {
    assert(!locked && kind == 0 && bytes == 65536);
    ++leaseCount; *base = leased; return allowLease;
}
static auto thor_modem_dma_lease = mockLease;
static uintptr_t mapPhys(uint64_t base, uint64_t size, OSSharedPtr<IOMemoryMap> &out) {
    assert(!locked && base==leased && size==8192);
    ++mapCount; out.ptr=allowMap ? &fakeMap : nullptr;
    return allowMap ? reinterpret_cast<uintptr_t>(reserved.data()) : 0;
}
static unsigned afterMetadataCalls;
static void observeMss() {
    assert(!locked && !gHost.modemFirmwareGptVerified && !gHost.modemFirmwareBlocks);
    ++afterMetadataCalls;
}
static void (*pong_thor_mss_after_metadata)() = observeMss;
#include "../../thor-v184-commits/NativeUfs/ModemFirmwareAccess.h"

static void readExact(const char *path,void *out,size_t bytes)
{
    FILE *f=fopen(path,"rb");
    assert(f && fread(out,1,bytes,f)==bytes);
    fclose(f);
}

int main(int argc,char **argv)
{
    assert(argc==4);
    readExact(argv[2],primary.data(),primary.size());
    readExact(argv[3],backup.data(),backup.size());
    const int fd=open(argv[1],O_RDONLY);
    assert(fd>=0);
    void *mapping=mmap(nullptr,kModemFirmwareSlotBytes,PROT_READ,MAP_PRIVATE,fd,0);
    assert(mapping!=MAP_FAILED);
    fat=static_cast<const uint8_t*>(mapping);
    reserved.fill(0xa5a5a5a5);
    modemFirmwareFullVerify(nullptr,nullptr);
    assert(strstr(receipt,"pas=4 metadata=staged physical=0xa1000000 bytes=5884"));
    assert(leaseCount == 1 && mapCount == 1);
    assert(afterMetadataCalls == 1);
    uint8_t digest[32];
    CC_SHA256(reserved.data(),5884,digest);
    assert(!memcmp(digest,kThorModemMdtDigest,32));
    for(size_t i=5884/4;i<8192/4;++i) assert(!reserved[i]);
    for(size_t i=8192/4;i<reserved.size();++i) assert(reserved[i]==0xa5a5a5a5);
    assert(readCount>26000 && readCount<100000 && !gHost.modemFirmwareGptVerified && !gHost.modemFirmwareBlocks);
    fputs(receipt,stdout);
    ModemFirmwareProbe probe{};
    probe.readBudget=96;
    probe.cachedBlock=UINT64_MAX;
    ThorModemFat::Volume volume{};
    assert(!modemFirmwareAdmit(probe) && !modemFirmwareOpen(probe,volume));
    for (unsigned i=1; i<kThorModemMdtHeaders-1; ++i) {
        ThorModemFat::File piece{};
        if (thorModemPayload(probe.metadata,i,piece) && piece.size>1024*1024) {
            corruptLba=kModemFirmwareSlotStart[0]+(volume.clusterOffset(piece.cluster)+4096)/4096;
            break;
        }
    }
    assert(corruptLba!=UINT64_MAX);
    uint64_t out=1;
    reserved.fill(0xbaadbaad);
    allowLease=false;
    assert(!strcmp(modemFirmwareStageMetadata(probe.metadata,out),"lease-unavailable") && out==0);
    allowLease=true;
    leased=1; assert(!strcmp(modemFirmwareStageMetadata(probe.metadata,out),"lease-unavailable"));
    leased=0xfffff000; assert(!strcmp(modemFirmwareStageMetadata(probe.metadata,out),"lease-unavailable"));
    leased=0xa1000000; allowMap=false;
    assert(!strcmp(modemFirmwareStageMetadata(probe.metadata,out),"map-failed"));
    allowMap=true; fakeMap.bytes=4096;
    assert(!strcmp(modemFirmwareStageMetadata(probe.metadata,out),"map-failed"));
    fakeMap.bytes=8192;
    assert(mapCount==3);
    for(auto word:reserved)assert(word==0xbaadbaad);
    const auto corrupt = corruptLba;
    corruptLba=UINT64_MAX;
    allowMap=false;
    modemFirmwareFullVerify(nullptr,nullptr);
    assert(strstr(receipt,"metadata=map-failed") && afterMetadataCalls==1);
    allowMap=true;
    pong_thor_mss_after_metadata=nullptr;
    modemFirmwareFullVerify(nullptr,nullptr);
    assert(strstr(receipt,"metadata=staged") && afterMetadataCalls==1);
    pong_thor_mss_after_metadata=observeMss;
    corruptLba=corrupt;
    reserved.fill(0xbaadbaad);
    const unsigned attempts=leaseCount;
    modemFirmwareFullVerify(nullptr,nullptr);
    assert(strstr(receipt,"state=segment-digest-mismatch") && !gHost.modemFirmwareGptVerified);
    fputs(receipt,stdout);
    corruptLba=UINT64_MAX;
    progressEachRead=NSEC_PER_SEC;
    modemFirmwareFullVerify(nullptr,nullptr);
    assert(strstr(receipt,"state=deadline") && !gHost.modemFirmwareGptVerified);
    fputs(receipt,stdout);
    assert(leaseCount == attempts);
    for(auto word:reserved)assert(word==0xbaadbaad);
    assert(afterMetadataCalls == 1);
    puts("PASS one post-teardown callback, absent hook, failed staging, corrupt payload and deadline");
    puts("PASS stock 27 segments, staged SHA-256, zero padding, untouched lease tail, invalid/unaligned/overflow leases, absent/short mapping, corrupt payload and deadline suppress staging");
    munmap(mapping,kModemFirmwareSlotBytes);
    close(fd);
}
