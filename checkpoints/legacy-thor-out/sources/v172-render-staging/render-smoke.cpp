#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <future>
#include <mutex>
#include <thread>

using namespace std::chrono_literals;
using IOReturn = int;
enum { kIOReturnSuccess, kIOReturnTimeout, kIOReturnBusy, kIOReturnNotReady };
enum { THREAD_AWAKENED, THREAD_TIMED_OUT, THREAD_INTERRUPTED, THREAD_ABORTSAFE };
static constexpr int kMillisecondScale = 1;
static constexpr unsigned SWAP_QUEUE = 2, SWAP_SIZE = sizeof(uint32_t), SWAP_ID = 0;
static constexpr uint32_t MINISURF_TABLE_SIZE = 16;
using IOLock = std::timed_mutex;

static void IOLockLock(IOLock *lock) { lock->lock(); }
static void IOLockUnlock(IOLock *lock) { lock->unlock(); }
static void clock_interval_to_deadline(uint32_t n, int, uint64_t *t) { *t = n; }
static uint32_t swapWord(const uint32_t *word, unsigned index) { return word[index]; }
static unsigned sleepCalls;
static int sleepResult;
static void (*sleepCompletion)();
static int IOLockSleepDeadline(IOLock *lock, void *, uint64_t, int mode) {
    assert(mode == THREAD_ABORTSAFE);
    ++sleepCalls;
    IOLockUnlock(lock);
    if (sleepCompletion) sleepCompletion();
    IOLockLock(lock);
    return sleepResult;
}

class IOMobileFramebuffer {
public:
    unsigned fSwapFirst = 0, fSwapsWaiting = 0;
    uint32_t fSwap[SWAP_QUEUE][SWAP_SIZE / sizeof(uint32_t)] = {};
    struct { uint32_t id; IOReturn result; } fRetired[64] = {};
    IOLock mutex;
    IOLock *fSwapLock = &mutex;
    IOReturn waitSwap(uint32_t, uint32_t, uint64_t);
};

struct MiniIOSurface {
    uint32_t sid, holders;
    struct { uint32_t allocSize; } info;
    unsigned releases = 0;
    void (*destruct)() = nullptr;
    void release() {
        assert(holders == 0 && ++releases == 1);
        if (destruct) destruct();
    }
};

static IOLock registry;
static IOLock *gSurfaceLock = &registry;
static MiniIOSurface *gSurfaceTable[MINISURF_TABLE_SIZE] = {};
static uint32_t gSurfaceCount, gSurfaceBytes, accountedRemovals;
static void surfaceAccountMemory(const MiniIOSurface *object, bool add) {
    assert(!add && object->holders == 0 && !gSurfaceTable[object->sid]);
    ++accountedRemovals;
}

#if BEFORE
#include "test-before.inc"
#else
#include "test-after.inc"
#endif

static IOMobileFramebuffer framebuffer;
static constexpr uint32_t target = 73;
static void retire()
{
    std::lock_guard<IOLock> lock(framebuffer.mutex);
    framebuffer.fRetired[target % 64] = {target, kIOReturnNotReady};
}
static void testSwap()
{
    assert(framebuffer.waitSwap(0, 0, 0) == kIOReturnSuccess);
    assert(framebuffer.waitSwap(target, 0x80000000u, 1) == kIOReturnBusy);
    assert(sleepCalls == 0);
    sleepCompletion = nullptr;
    sleepResult = THREAD_TIMED_OUT;
    assert(framebuffer.waitSwap(target, 0, 1) == kIOReturnTimeout);
    assert(sleepCalls == 1);
    sleepCompletion = retire;
    for (const int result : {THREAD_TIMED_OUT, THREAD_INTERRUPTED, THREAD_AWAKENED}) {
        framebuffer.fRetired[target % 64] = {};
        sleepResult = result;
        const int actual = framebuffer.waitSwap(target, 0, 1);
        const int expected = BEFORE && result != THREAD_AWAKENED ? kIOReturnTimeout : kIOReturnNotReady;
        assert(actual == expected);
        printf("swap completed during %d wait: status=%d retired=%u\n", result, actual,
               framebuffer.fRetired[target % 64].id);
    }
    assert(sleepCalls == 4);
    assert(framebuffer.waitSwap(target, 0x80000000u, 1) == kIOReturnNotReady);
    framebuffer.fSwapsWaiting = 1;
    framebuffer.fSwap[0][SWAP_ID] = target;
    assert(framebuffer.waitSwap(0, 0, 1) == kIOReturnNotReady);
    assert(sleepCalls == 4);
}

static std::promise<void> teardownEntered;
static std::promise<void> resumeTeardown;
static void blockingTeardown()
{
    teardownEntered.set_value();
    resumeTeardown.get_future().wait();
}
static void testSurface()
{
    MiniIOSurface live = {1, 1, {4096}};
    MiniIOSurface retiring = {2, 1, {8192}, 0, blockingTeardown};
    gSurfaceTable[1] = &live;
    gSurfaceTable[2] = &retiring;
    gSurfaceCount = 2;
    gSurfaceBytes = 12288;

    assert(MiniIOSurfaceCopy(1) == &live && live.holders == 2);
    MiniIOSurfaceDrop(&live);
    assert(live.holders == 1 && live.releases == 0 && gSurfaceCount == 2 && accountedRemovals == 0);
    MiniIOSurfaceDrop(nullptr);
    assert(gSurfaceTable[1] == &live);

    auto entered = teardownEntered.get_future();
    std::thread finalDrop([&] { MiniIOSurfaceDrop(&retiring); });
    assert(entered.wait_for(2s) == std::future_status::ready);
    const bool lookupCanProceed = registry.try_lock_for(50ms);
    assert(lookupCanProceed != bool(BEFORE));
    if (lookupCanProceed) {
        assert(!gSurfaceTable[2] && gSurfaceTable[1] == &live);
        assert(gSurfaceCount == 1 && gSurfaceBytes == 4096 && accountedRemovals == 1);
        registry.unlock();
        assert(MiniIOSurfaceCopy(2) == nullptr && MiniIOSurfaceCopy(1) == &live);
        MiniIOSurfaceDrop(&live);
    }
    printf("registry free during final teardown=%d\n", lookupCanProceed);
    resumeTeardown.set_value();
    finalDrop.join();
    assert(retiring.releases == 1 && retiring.holders == 0);
    assert(live.holders == 1 && !live.releases);
    {
        std::lock_guard<IOLock> lock(registry);
        surfaceUnhold(&live);
    }
    assert(live.releases == 1 && live.holders == 0);
    assert(!gSurfaceCount && !gSurfaceBytes && accountedRemovals == 2);
    assert(MiniIOSurfaceCopy(1) == nullptr && MiniIOSurfaceCopy(2) == nullptr);
}

int main()
{
    testSwap();
    testSurface();
    puts("PASS exact-kernel-body wait recheck and surface ownership/teardown");
}
