#include <cassert>
#include <mutex>
#include <thread>
#include <atomic>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include "QcomSmem.h"
#include "QcomSmp2p.h"
#include "QcomScm.h"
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

using IOLock = std::mutex;
IOLock local;
IOLock *smemLock = &local;
std::atomic_uint attempts{0};
void initLock(IOLock **slot) { (void)slot; }
void IOLockLock(IOLock *lock) { ++attempts; lock->lock(); }
void IOLockUnlock(IOLock *lock) { lock->unlock(); }
void IODelay(unsigned) {}
extern "C" bool pong_smem_lock(volatile uint32_t *mutex)
{
    initLock(&smemLock);
    IOLock *local = __atomic_load_n(&smemLock, __ATOMIC_ACQUIRE);
    if (!local || !mutex) return false;
    IOLockLock(local);
    for (unsigned i = 0; i < 1000; ++i) {
        if (*mutex == 0) {
            *mutex = 1;
            __asm__ volatile("dsb sy" ::: "memory");
            if (*mutex == 1) {
                __asm__ volatile("dmb osh" ::: "memory");
                return true;
            }
        }
        IODelay(10);
    }
    IOLockUnlock(local);
    return false;
}

extern "C" void pong_smem_unlock(volatile uint32_t *mutex)
{
    __asm__ volatile("dsb osh" ::: "memory");
    *mutex = 0;
    __asm__ volatile("dsb sy" ::: "memory");
    IOLockUnlock(smemLock);
}


constexpr int kIOReturnNotReady=-10;
uint32_t owner, ipc[1024];
uint64_t failedMap=0;
unsigned releases=0;
struct IOMemoryMap {
  void *address;
  uintptr_t getVirtualAddress() const {return uintptr_t(address);}
  void release() {++releases;}
};
IOMemoryMap smemRegion{ram},mutexRegion{&owner},ipccRegion{ipc};
IOMemoryMap *thorMapModemRange(uint64_t pa, uint32_t size) {
    if(pa==failedMap) return nullptr;
    if(pa==0x80900000 && size==sizeof(ram)) return &smemRegion;
    if(pa==0x1f43000 && size==4096) return &mutexRegion;
    assert(pa==0xed18000 && size==4096);return &ipccRegion;
}
char receipt[256];
void IOLog(const char *format,...) {
    va_list args; va_start(args,format); vsnprintf(receipt,sizeof(receipt),format,args);va_end(args);
}
void thorPublishMssStop()
{
    auto *smemMap = thorMapModemRange(0x80900000, 0x200000);
    auto *lockMap = smemMap ? thorMapModemRange(0x1f43000, 0x1000) : nullptr;
    auto *ipccMap = lockMap ? thorMapModemRange(0x0ed18000, 0x1000) : nullptr;
    const char *state = "map-failed";
    int status = kIOReturnNotReady;
    uint32_t stop = UINT32_MAX;
    if (ipccMap) {
        QcomSmem smem{reinterpret_cast<volatile uint8_t *>(smemMap->getVirtualAddress()), 0x200000};
        auto *mutex = reinterpret_cast<volatile uint32_t *>(lockMap->getVirtualAddress());
        state = "mutex-unavailable";
        if (pong_smem_lock(mutex)) {
            status = qcom_smem_mss_publish_stop(&smem);
            state = status == QcomSmemExists ? "existing" : "allocation-refused";
            if (status == QcomSmemOk) {
                status = qcom_smem_mss_host_stop(&smem, &stop);
                state = "readback-failed";
                if (status == QcomSmemOk && stop == 0) {
                    auto *send = reinterpret_cast<volatile uint32_t *>(ipccMap->getVirtualAddress() + QCOM_IPCC_SEND);
                    __asm__ volatile("dsb oshst" ::: "memory");
                    *send = qcom_ipcc_id(2, QCOM_IPCC_SIGNAL_SMP2P);
                    __asm__ volatile("dsb oshst" ::: "memory");
                    state = "published-and-notified";
                }
            }
            pong_smem_unlock(mutex);
        }
    }
    if (ipccMap) ipccMap->release();
    if (lockMap) lockMap->release();
    if (smemMap) smemMap->release();
    IOLog("THOR SMP2P V183: item=428 state=%s status=%d stop_bit=%d\n",
          state, status, status == QcomSmemOk && stop != UINT32_MAX ? (int)stop : -1);
}


int main() {
    setup(); uint32_t &send=ipc[QCOM_IPCC_SEND/4]; send=0xdeadbeef;
    owner=2; memcpy(saved,ram,sizeof(ram)); thorPublishMssStop();
    assert(owner==2 && send==0xdeadbeef && releases==3 && strstr(receipt,"mutex-unavailable") && !memcmp(saved,ram,sizeof(ram)));
    owner=1; thorPublishMssStop(); assert(owner==1 && send==0xdeadbeef && !memcmp(saved,ram,sizeof(ram)));
    owner=0; failedMap=0x0ed18000; thorPublishMssStop(); assert(send==0xdeadbeef && !memcmp(saved,ram,sizeof(ram)));
    failedMap=0; releases=0; thorPublishMssStop();
    assert(owner==0 && releases==3 && strstr(receipt,"published-and-notified") && send==0x20002);
    send=0xdeadbeef; memcpy(saved,ram,sizeof(ram)); thorPublishMssStop();
    assert(owner==0 && send==0xdeadbeef && strstr(receipt,"existing") && !memcmp(saved,ram,sizeof(ram)));
    assert(pong_smem_lock(&owner)); assert(owner==1);
    const unsigned before=attempts.load();std::atomic_bool acquired{false};
    std::thread other([&]{assert(pong_smem_lock(&owner));acquired=true;pong_smem_unlock(&owner);});
    while(attempts==before) std::this_thread::yield();
    assert(!acquired && owner==1);
    pong_smem_unlock(&owner);other.join();assert(acquired && owner==0);
    puts("PASS integrated publish/readback/doorbell, no inherited/contended lock theft or duplicate doorbell, map rejection and two-AP-thread serialization");
}
