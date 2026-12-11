#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <mutex>
#include <random>
#include <thread>
#include <unordered_map>
using IOReturn=int;
constexpr int kIOReturnSuccess=0,kIOReturnBusy=-20,kIOReturnTimeout=-11;
constexpr int kMillisecondScale=1,THREAD_ABORTSAFE=1,THREAD_AWAKENED=2;
constexpr unsigned SWAP_QUEUE=2;
struct IOLock{std::mutex gate;std::condition_variable cv;bool timeoutOnWake=false;};
static void IOLockLock(IOLock*p){p->gate.lock();}
static void IOLockUnlock(IOLock*p){p->gate.unlock();}
static void clock_interval_to_deadline(uint32_t ms,int,uint64_t *out){*out=std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count()+ms;}
static int IOLockSleepDeadline(IOLock*p,void*,uint64_t until,int){
 std::unique_lock<std::mutex> lock(p->gate,std::adopt_lock);
 auto r=p->cv.wait_until(lock,std::chrono::steady_clock::time_point(std::chrono::milliseconds(until)));
 lock.release();
 return r==std::cv_status::timeout || p->timeoutOnWake ? -1:THREAD_AWAKENED;
}
#define swapWord(s,unused) (*(s))

class IOMobileFramebuffer {
public:
 IOLock lk; IOLock *fSwapLock=&lk;
 unsigned fSwapsWaiting=0,fSwapFirst=0;
 unsigned fSwap[SWAP_QUEUE][1]{};
 struct{uint32_t id;IOReturn result;} fRetired[64]{};
 IOReturn waitSwap(uint32_t,uint32_t,uint64_t);
 void consume(uint32_t id,IOReturn result){fRetired[id%64]={id,result};}
};
IOReturn IOMobileFramebuffer::waitSwap(uint32_t id,uint32_t flags,uint64_t timeout)
{
#if XNU_PONG_ADRENO_PLATFORM
    const uint64_t began = mach_absolute_time();
    const uint32_t requested = id;
#endif
    uint64_t deadline;
    clock_interval_to_deadline((uint32_t)(timeout && timeout<1000?timeout:1000),kMillisecondScale,&deadline);
    IOReturn result = kIOReturnSuccess;
    IOLockLock(fSwapLock);
    const bool hasTarget = id != 0 || fSwapsWaiting != 0;
    if (!id && hasTarget) {
        const unsigned last=(fSwapFirst+fSwapsWaiting-1)%SWAP_QUEUE;
        id=swapWord(fSwap[last],SWAP_ID);
    }
    if (hasTarget) {
        while (fRetired[id%64].id != id) {
            if (flags & 0x80000000u) {
                result = kIOReturnBusy;
                break;
            }
            /* The presenter can retire this ID before sleep reacquires fSwapLock. */
            if (IOLockSleepDeadline(fSwapLock, &fSwapsWaiting, deadline, THREAD_ABORTSAFE) != THREAD_AWAKENED &&
                fRetired[id%64].id != id) {
                result = kIOReturnTimeout;
                break;
            }
        }
        if (result == kIOReturnSuccess) {
            result = fRetired[id%64].result;
        }
    }
#if XNU_PONG_ADRENO_PLATFORM
    const uint32_t slotID = fRetired[id%64].id;
    const unsigned queued = fSwapsWaiting;
#endif
    IOLockUnlock(fSwapLock);
#if XNU_PONG_ADRENO_PLATFORM
    const uint64_t elapsed = micros(mach_absolute_time() - began);
    if (elapsed >= kSlowDisplayUs &&
        __atomic_fetch_add(&gSlowSwapWaitReceipts, 1, __ATOMIC_RELAXED) < kDisplayReceiptLimit) {
        IOLog("PONG SWAP WAIT: at_us=%llu elapsed_us=%llu requested=%u id=%u flags=%#x "
            "slot_id=%u queued=%u result=%#x\n", micros(began), elapsed, requested, id,
            flags, slotID, queued, static_cast<unsigned>(result));
    }
#endif
    return result;
}


int main(){IOMobileFramebuffer f;for(unsigned i=1;i<=64;++i) f.consume(i,0);
assert(f.waitSwap(1,0x80000000u,0)==0);f.consume(65,0);
assert(f.waitSwap(1,0x80000000u,0)==kIOReturnBusy);
assert(f.waitSwap(1,0,3)==kIOReturnTimeout);
assert(f.waitSwap(65,0x80000000u,0)==0);
puts("v201 production control, 65 actual presentations: old ID 1 falsely BUSY on poll and TIMEOUT on blocking query, new 65 succeeds.");}
