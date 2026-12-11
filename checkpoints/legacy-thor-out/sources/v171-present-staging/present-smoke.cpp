#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <future>
#include <mutex>
#include <thread>

#define XNU_PONG_ADRENO_PLATFORM 1

constexpr unsigned SWAP_QUEUE = 2;
constexpr unsigned SWAP_LAYERS = 4;
constexpr size_t SWAP_SIZE = 64;
constexpr unsigned SWAP_ID = 0;
constexpr unsigned SWAP_SURFACE(unsigned layer) { return 4 + 4 * layer; }
constexpr uint64_t NSEC_PER_SEC = 1'000'000'000;
constexpr uint64_t NSEC_PER_MSEC = 1'000'000;
constexpr uint64_t kMillisecondScale = NSEC_PER_MSEC;
constexpr unsigned FRAME_PAUSE = 50;
constexpr unsigned SWAP_HELD_MS = 700;
constexpr int THREAD_UNINT = 1;
constexpr int THREAD_TIMED_OUT = 2;
constexpr int kIOReturnSuccess = 0;
constexpr int kIOReturnTimeout = 3;
using IOReturn = int;
using AbsoluteTime = uint64_t;

struct MiniIOSurface {
    std::atomic<int> holders{};
};
struct IOLock {
    std::mutex mutex;
};
static MiniIOSurface sharedSurfaces[8];
static std::mutex captureLock;
static std::condition_variable captureWake;
static int blockedSurface;
static bool inCopy, releaseCopy;
static std::atomic<unsigned> waitCount, wakeCount;
static std::atomic<uint64_t> clockTicks{10'000'000};
static thread_local IOLock *currentSwapLock;
static unsigned gTouchLat;
static uint64_t gThorFrameEnqueues;

static void IOLockLock(IOLock *lock)
{
    lock->mutex.lock();
    assert(!currentSwapLock);
    currentSwapLock = lock;
}
static void IOLockUnlock(IOLock *lock)
{
    assert(currentSwapLock == lock);
    currentSwapLock = nullptr;
    lock->mutex.unlock();
}
static void IOLockWakeup(IOLock *lock, void *, bool)
{
    assert(currentSwapLock == lock);
    ++wakeCount;
}
static int IOLockSleepDeadline(IOLock *lock, void *, uint64_t deadline, int policy)
{
    assert(currentSwapLock == lock && policy == THREAD_UNINT);
    assert(deadline != 0);
    ++waitCount;
    return THREAD_TIMED_OUT;
}

static MiniIOSurface *MiniIOSurfaceCopy(uint32_t sid)
{
    assert(!currentSwapLock);
    if (sid >= sizeof(sharedSurfaces) / sizeof(sharedSurfaces[0])) {
        return nullptr;
    }
    std::unique_lock<std::mutex> guard(captureLock);
    if (static_cast<unsigned>(blockedSurface) == sid) {
        inCopy = true;
        captureWake.notify_all();
        captureWake.wait(guard, [] { return releaseCopy; });
    }
    ++sharedSurfaces[sid].holders;
    return &sharedSurfaces[sid];
}
static void MiniIOSurfaceDrop(MiniIOSurface *surface)
{
    assert(!currentSwapLock);
    if (surface) {
        const auto before = surface->holders.fetch_sub(1);
        assert(before > 0);
    }
}

static unsigned swapWord(const uint8_t *bytes, size_t offset)
{
    uint32_t word;
    memcpy(&word, bytes + offset, sizeof(word));
    return word;
}
static void putWord(uint8_t *bytes, size_t offset, uint32_t value)
{
    memcpy(bytes + offset, &value, sizeof(value));
}
static uint64_t mach_absolute_time()
{
    return clockTicks.fetch_add(10'000);
}
static uint64_t micros(uint64_t ticks) { return ticks / 1000; }
static void nanoseconds_to_absolutetime(uint64_t ns, uint64_t *ticks) { *ticks = ns; }
static void clock_interval_to_deadline(uint64_t value, uint64_t unit, uint64_t *deadline)
{
    *deadline = clockTicks.load() + unit * value;
}
static void proc_selfname(char *target, size_t size) { snprintf(target, size, "backboardd"); }
static int proc_selfpid() { return 41; }
#define IOLog(format, ...) ((void)printf(format, __VA_ARGS__))

struct IOMobileFramebuffer {
    uint32_t fRefreshHz = 120;
    IOLock queueLock;
    IOLock *fSwapLock = &queueLock;
    bool fThorRetainedCadence = true;
    uint64_t fSwapTime = 0;
    uint32_t fStatSwapsLate = 0, fStatHeld = 0, fStatLost = 0;
    unsigned fSwapFirst = 0, fSwapsWaiting = 0;
    char fSwapWho[SWAP_QUEUE][20]{};
    int fSwapWhoPid[SWAP_QUEUE]{};
    uint8_t fSwap[SWAP_QUEUE][SWAP_SIZE]{};
    MiniIOSurface *fSwapSurfaces[SWAP_QUEUE][SWAP_LAYERS]{};
    uint64_t fSwapEnqueued[SWAP_QUEUE]{};
    unsigned swapQueue() const { return SWAP_QUEUE; }
    IOReturn present(const uint8_t *swap);
};

#include "present-after.inc"

static void releaseSlot(IOMobileFramebuffer &fb, unsigned slot)
{
    for (auto *&surface : fb.fSwapSurfaces[slot]) {
        MiniIOSurfaceDrop(surface);
        surface = nullptr;
    }
}

int main()
{
    IOMobileFramebuffer fb;
    uint8_t swap[SWAP_SIZE]{};
    putWord(swap, SWAP_ID, 177);
    putWord(swap, SWAP_SURFACE(0), 1);
    putWord(swap, SWAP_SURFACE(2), 2);
    putWord(swap, SWAP_SURFACE(3), 99);
    assert(fb.present(swap) == kIOReturnSuccess);
    assert(fb.fSwapsWaiting == 1 && swapWord(fb.fSwap[0], SWAP_ID) == 177);
    assert(fb.fSwapWhoPid[0] == 41 && strcmp(fb.fSwapWho[0], "backboardd") == 0);
    assert(fb.fSwapSurfaces[0][0] == &sharedSurfaces[1] && fb.fSwapSurfaces[0][1] == nullptr);
    assert(fb.fSwapSurfaces[0][2] == &sharedSurfaces[2] && fb.fSwapSurfaces[0][3] == nullptr);
    assert(sharedSurfaces[1].holders == 1 && sharedSurfaces[2].holders == 1);
    assert(fb.fSwapEnqueued[0] && gThorFrameEnqueues == 1 && wakeCount == 1);
    puts("PASS queue takes ownership of retained surfaces; zero/missing layers unchanged");

    fb.fSwapsWaiting = SWAP_QUEUE;
    assert(fb.present(swap) == kIOReturnTimeout);
    assert(waitCount == 1 && fb.fStatHeld == 1 && fb.fStatLost == 1);
    assert(fb.fSwapsWaiting == SWAP_QUEUE && gThorFrameEnqueues == 1 && wakeCount == 1);
    assert(swapWord(fb.fSwap[0], SWAP_ID) == 177);
    assert(sharedSurfaces[1].holders == 1 && sharedSurfaces[2].holders == 1);
    puts("PASS full queue timeout leaves queue intact and releases the pending references outside its lock");

    blockedSurface = 1;
    putWord(swap, SWAP_ID, 178);
    auto producer = std::async(std::launch::async, [&] { return fb.present(swap); });
    {
        std::unique_lock<std::mutex> guard(captureLock);
        assert(captureWake.wait_for(guard, std::chrono::seconds(2), [] { return inCopy; }));
    }
    auto consumer = std::async(std::launch::async, [&] {
        IOLockLock(fb.fSwapLock);
        assert(fb.fSwapsWaiting == SWAP_QUEUE);
        assert(swapWord(fb.fSwap[0], SWAP_ID) == 177);
        fb.fSwapFirst = 1;
        fb.fSwapsWaiting = 1;
        IOLockUnlock(fb.fSwapLock);
        releaseSlot(fb, 0);
    });
    assert(consumer.wait_for(std::chrono::seconds(2)) == std::future_status::ready);
    consumer.get();
    assert(producer.wait_for(std::chrono::milliseconds(0)) == std::future_status::timeout);
    {
        std::lock_guard<std::mutex> guard(captureLock);
        releaseCopy = true;
        captureWake.notify_all();
    }
    assert(producer.get() == kIOReturnSuccess);
    assert(fb.fSwapsWaiting == SWAP_QUEUE && swapWord(fb.fSwap[0], SWAP_ID) == 178);
    assert(sharedSurfaces[1].holders == 1 && sharedSurfaces[2].holders == 1);
    assert(gThorFrameEnqueues == 2);
    releaseSlot(fb, 0);
    assert(sharedSurfaces[1].holders == 0 && sharedSurfaces[2].holders == 0);
    puts("PASS queued work retires while a separate producer is blocked in IOSurface lookup");
}
