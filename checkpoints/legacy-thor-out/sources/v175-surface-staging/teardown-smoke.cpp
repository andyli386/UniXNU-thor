#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <mutex>
#include <thread>

using namespace std::chrono_literals;
using IOReturn = int;
constexpr IOReturn kIOReturnSuccess = 0, kIOReturnNotFound = 1;

static thread_local bool locked;
static std::mutex registry;
static auto *gSurfaceLock = &registry;
static void IOLockLock(std::mutex *lock) { lock->lock(); assert(!locked); locked = true; }
static void IOLockUnlock(std::mutex *lock) { assert(locked); locked = false; lock->unlock(); }
static std::atomic<unsigned> wakes;
static void IOLockWakeup(std::mutex *, const void *, bool) { assert(locked); ++wakes; }
static unsigned gSurfaceCount, gSurfaceBytes, accounting;
static uint64_t mach_absolute_time() { return 0; }
static void absolutetime_to_nanoseconds(uint64_t value,uint64_t *out) { *out = value; }
static int proc_selfpid() { assert(!locked); return 33; }
template <typename... T> static void IOLog(const char *, T...) { assert(!locked); }
#define IODelete(ptr, type, capacity) do { assert(!locked && capacity); delete[] ptr; } while (0)
#define OSSafeReleaseNULL(x) do { if (x) { auto *owned = x; x = nullptr; owned->release(); } } while (0)

struct MiniIOSurface {
    unsigned sid, holders;
    unsigned useCount[2] = {};
    struct { unsigned allocSize = 4096; } info;
    struct Shared { uint64_t useCount = 0; } sh;
    Shared *shared() { return &sh; }
    std::atomic<unsigned> physical_refs{1}, destroyed{0}, live_maps{0};
    unsigned gpuWriters = 0;
    bool gpuFailed = false;
    MiniIOSurface(unsigned id, unsigned count) : sid(id), holders(count) {}
    void retain() { assert(locked && physical_refs > 0); ++physical_refs; }
    void release() {
        auto before = physical_refs.fetch_sub(1);
        assert(before > 0);
        if (before == 1) {
            assert(!locked && live_maps == 0 && destroyed++ == 0);
        }
    }
};
static MiniIOSurface *gSurfaceTable[8]{};
static void surfaceAccountMemory(MiniIOSurface *, bool added) {assert(locked && !added);++accounting;}

struct Pause {
    std::mutex mutex;
    std::condition_variable change;
    bool entered = false, resumed = false;
    void hold() {
        std::unique_lock lock(mutex);
        entered = true;
        change.notify_all();
        assert(change.wait_for(lock, 4s, [&]{return resumed;}));
    }
    void wait() {
        std::unique_lock lock(mutex);
        assert(change.wait_for(lock, 4s, [&]{return entered;}));
    }
    void resume() {
        std::scoped_lock lock(mutex);
        resumed = true;
        change.notify_all();
    }
};

struct FakeMap {
    MiniIOSurface &s;
    Pause *pause = nullptr;
    unsigned released = 0;
    FakeMap(MiniIOSurface &surface, Pause *hold = nullptr) : s(surface), pause(hold) {++s.live_maps;}
    void release() {
        assert(!locked && released++ == 0 && s.physical_refs > 0 && s.destroyed == 0);
        if (pause) pause->hold();
        --s.live_maps;
    }
};
struct minisurf_client_ref {
    MiniIOSurface *surface;
    FakeMap *map, *pixelMap;
    uint32_t use[2];
    bool detached, ownershipAuthorized;
};
struct IOUserClient {
    bool isInactive() { return inactive; }
    void terminate() { inactive = true; }
    void free() {}
    std::atomic<bool> inactive{false};
};
struct IOSurfaceRootUserClient : IOUserClient {
    struct { MiniIOSurface *surface; uint32_t writers; } fGpuHolds[256] = {};
    bool fClosing = false;
    minisurf_client_ref *fRefs = nullptr;
    uint32_t fRefCount = 0, fRefCapacity = 0;
    FakeMap *fCoreVideoKeys = nullptr;
    IOReturn clientClose();
    void free();
    void closeSurfaces();
    unsigned poisonGpuHolds();
    minisurf_client_ref *findRef(uint32_t sid, bool detached);
    minisurf_client_ref takeRef(minisurf_client_ref *ref);
    void dropRef(minisurf_client_ref *ref);
    IOReturn trapRelease(void *, void *, void *, void *, void *, void *);
};

#include "exact-bodies.inc"

static void publish(MiniIOSurface &surface) {
    gSurfaceTable[surface.sid] = &surface;
    ++gSurfaceCount;
    gSurfaceBytes += surface.info.allocSize;
}

int main() {
    MiniIOSurface one(1, 3), shared(2, 2), gpu_only(3, 1);
    publish(one);publish(shared);publish(gpu_only);
    one.gpuWriters = 2; gpu_only.gpuWriters = 7;
    one.useCount[0] = 8; one.useCount[1] = 5;
    shared.useCount[0] = 4; shared.useCount[1] = 6;

    Pause paused, other_finished;
    FakeMap first(one), first_pixel(one), second(one, &paused), common(shared);
    IOSurfaceRootUserClient client;
    client.fGpuHolds[0] = {&one, 2};
    client.fGpuHolds[7] = {&gpu_only, 7};
    client.fRefs = new minisurf_client_ref[3]{
        {&shared, &common, nullptr, {2, 1}, false, false},
        {&one, &first, &first_pixel, {3, 1}, false, false},
        {&one, &second, nullptr, {5, 4}, true, false},
    };
    client.fRefCount = client.fRefCapacity = 3;
    std::thread dying([&]{assert(client.clientClose() == kIOReturnSuccess);});
    paused.wait();
    std::thread other([&]{
        IOLockLock(gSurfaceLock);
        assert(gSurfaceTable[1] == nullptr && gSurfaceTable[3] == nullptr);
        assert(gSurfaceTable[2] == &shared && shared.holders == 1);
        assert(one.gpuFailed && one.gpuWriters == 0 && one.sh.useCount == 0);
        assert(shared.sh.useCount == (uint64_t(5) << 32 | 2));
        assert(client.fRefCount == 0 && client.fClosing);
        IOLockUnlock(gSurfaceLock);
        assert(gpu_only.destroyed == 1 && one.destroyed == 0);
        MiniIOSurfaceDrop(&shared);  // The detached mapping still owns an OSObject ref.
        assert(shared.physical_refs == 1 && shared.destroyed == 0);
        client.closeSurfaces();     // Re-entrant close while the first is outside the lock.
        assert(wakes == 2);
        other_finished.hold();
    });
    other_finished.wait();  // Succeeds while the first mapping destructor is blocked.
    paused.resume();
    other_finished.resume();
    dying.join();
    other.join();
    client.free();             // Close followed by finalizer releases nothing twice.
    assert(one.destroyed == 1 && shared.destroyed == 1 && gpu_only.destroyed == 1);
    assert(first.released == 1 && first_pixel.released == 1 && second.released == 1 && common.released == 1);
    assert(gSurfaceCount == 0 && gSurfaceBytes == 0 && accounting == 3);

    MiniIOSurface a(1, 1), b(2, 1);
    publish(a);publish(b);
    FakeMap a_map(a), b_map(b);
    IOSurfaceRootUserClient live;
    live.fRefs = new minisurf_client_ref[2]{
        {&a, &a_map, nullptr, {0, 0}, true, false},
        {&b, &b_map, nullptr, {0, 0}, false, false},
    };
    live.fRefCount = live.fRefCapacity = 2;
    assert(live.trapRelease(reinterpret_cast<void *>(1), nullptr, nullptr, nullptr, nullptr, nullptr) == kIOReturnSuccess);
    assert(live.trapRelease(reinterpret_cast<void *>(1), nullptr, nullptr, nullptr, nullptr, nullptr) == kIOReturnNotFound);
    assert(a.destroyed == 1 && a_map.released == 1 && live.fRefCount == 1 && live.fRefs[0].surface == &b);
    live.free();
    assert(b.destroyed == 1 && b_map.released == 1 && gSurfaceCount == 0 && accounting == 5);
    std::puts("PASS exact teardown: immediate unpublish, accounting, GPU wake/poison, unlocked second worker, shared wrapped-map lifetime, duplicate close/free, trap swap-removal");
}
