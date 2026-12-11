#include <cassert>
#include <cstdint>
#include <cstdio>
struct NativeAdrenoWaitTrace {
    uint64_t first_read_us=0, qualified_us=0, acquire_begin_us=0, acquire_end_us=0;
    uint64_t cp_end_est_us=0, irq_candidate_us=0;
    uint32_t first_value=0, qualified_value=0;
};
struct NativeAdrenoRingClock {
    void *cookie;
    uint64_t (*now_us)(void *);
    /* Optional; may sleep. Never used before a successful submit. */
    int (*idle)(void *);
    /* Optional advisory check and pause, armed against the same IRQ generation. */
    bool (*idle_if_fence_pending)(void *,uint32_t)=nullptr;
    NativeAdrenoWaitTrace *wait_trace=nullptr;
};
static void recordWaitRead(const NativeAdrenoRingClock *clock, uint32_t target, uint32_t value)
{
    if (!clock || !clock->wait_trace || !clock->now_us) return;
    auto &trace = *clock->wait_trace;
    if (!trace.first_read_us || (value >= target && !trace.qualified_us)) {
        const uint64_t now = clock->now_us(clock->cookie);
        if (!trace.first_read_us) {
            trace.first_read_us = now;
            trace.first_value = value;
        }
        if (value >= target && !trace.qualified_us) {
            trace.qualified_us = now;
            trace.qualified_value = value;
        }
    }
}
struct WaitOrigin {
    unsigned busy=0;
    uint32_t pid=0, fence=0;
    uint64_t poll_us=0, block_us=0;
};
static WaitOrigin gWaitOrigins[256]{};
static uint32_t gWaitOriginBusy=0;

static WaitOrigin waitOrigin(uint32_t pid, uint32_t fence, uint64_t entry, bool blocking)
{
    auto &origin = gWaitOrigins[fence % (sizeof(gWaitOrigins) / sizeof(gWaitOrigins[0]))];
    unsigned expected = 0;
    if (!__atomic_compare_exchange_n(&origin.busy, &expected, 1, false,
        __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
        __atomic_fetch_add(&gWaitOriginBusy, 1, __ATOMIC_RELAXED);
        return {};
    }
    if (origin.pid != pid || origin.fence != fence) {
        origin.pid = pid;
        origin.fence = fence;
        origin.poll_us = origin.block_us = 0;
    }
    auto &first = blocking ? origin.block_us : origin.poll_us;
    if (entry && (!first || entry < first)) first = entry;
    WaitOrigin result{};
    result.poll_us = origin.poll_us;
    result.block_us = origin.block_us;
    __atomic_store_n(&origin.busy, 0, __ATOMIC_RELEASE);
    return result;
}

static uint64_t now(void *ptr) { return *static_cast<uint64_t *>(ptr); }
int main()
{
    auto first = waitOrigin(41, 10467, 1100, false);
    assert(first.poll_us == 1100 && first.block_us == 0);
    first = waitOrigin(41, 10467, 2100, true);
    assert(first.poll_us == 1100 && first.block_us == 2100);
    first = waitOrigin(41, 10467, 2000, true);
    assert(first.poll_us == 1100 && first.block_us == 2000);
    first = waitOrigin(41, 10467, 2400, false);
    assert(first.poll_us == 1100 && first.block_us == 2000);
    auto &slot = gWaitOrigins[10467 % 256];
    __atomic_store_n(&slot.busy, 1, __ATOMIC_RELEASE);
    first = waitOrigin(41, 10467, 900, false);
    assert(first.poll_us == 0 && first.block_us == 0 && gWaitOriginBusy == 1);
    __atomic_store_n(&slot.busy, 0, __ATOMIC_RELEASE);
    first = waitOrigin(41, 10467 + 256, 4000, true);
    assert(first.poll_us == 0 && first.block_us == 4000);
    first = waitOrigin(91, 10467 + 256, 5500, false);
    assert(first.poll_us == 5500 && first.block_us == 0);

    NativeAdrenoWaitTrace trace;
    uint64_t time = 1500;
    NativeAdrenoRingClock board{&time, now, nullptr, nullptr, &trace};
    recordWaitRead(nullptr, 59, 58);
    assert(trace.first_read_us == 0);
    recordWaitRead(&board, 59, 58);
    assert(trace.first_read_us == 1500 && trace.first_value == 58 && trace.qualified_us == 0);
    time = 1700;
    recordWaitRead(&board, 59, 60);
    assert(trace.first_read_us == 1500 && trace.first_value == 58);
    assert(trace.qualified_us == 1700 && trace.qualified_value == 60);
    time = 1900;
    recordWaitRead(&board, 59, 62);
    assert(trace.qualified_us == 1700 && trace.qualified_value == 60);
    puts("v163 earliest wait selection, collision, busy slot, and qualified read PASS");
}
