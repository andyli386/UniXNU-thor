#include <array>
#include <cassert>
#include <cerrno>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

static constexpr uint64_t NSEC_PER_MSEC = 1000000, NSEC_PER_SEC = 1000000000;
static constexpr unsigned kSwitcherCueLimit = 96;
static constexpr int THREAD_CALL_PRIORITY_LOW = 0;
struct ThorSwitcherCue { uint64_t user, kernel; unsigned phase; };
static std::array<ThorSwitcherCue, kSwitcherCueLimit> gSwitcherCues;
static unsigned gSwitcherCueCount, gSwitcherLostCues;
static bool gSwitcherTraceSealed, locked, allocationFail;
static uint64_t gSwitcherTraceStart, gSwitcherTraceEnd, gSwitcherHardEnd, now, lastDeadline;
static unsigned schedules, allocs;
static int gSwitcherTraceCall, thor_switcher_trace_lock;
static std::vector<std::string> receipts;

static uint64_t mach_absolute_time() { return now; }
static uint64_t thorSwitcherMicros(uint64_t ticks) { return ticks / 1000; }
static void nanoseconds_to_absolutetime(uint64_t ns, uint64_t *dest) { *dest = ns; }
static void thorSwitcherReport(int, int) {}
static void lck_mtx_lock(int *) { assert(!locked); locked = true; }
static void lck_mtx_unlock(int *) { assert(locked); locked = false; }
static int thread_call_allocate_with_priority(void (*)(int, int), void *, int)
{
    assert(locked);
    ++allocs;
    return !allocationFail;
}
static void thread_call_enter_delayed(int ref, uint64_t deadline)
{
    assert(locked && ref == 1);
    ++schedules;
    lastDeadline = deadline;
}
static void IOLog(const char *fmt, ...)
{
    assert(!locked);
    char line[192];
    va_list ap;
    va_start(ap, fmt);
    assert(vsnprintf(line, sizeof line, fmt, ap) > 0);
    va_end(ap);
    receipts.emplace_back(line);
}
#include "cue-under-test.inc"

int main()
{
    now = 1000000000;
    assert(thor_switcher_trace_arm(4, now) == EINVAL);
    assert(thor_switcher_trace_arm(1, now + 1) == EINVAL);
    assert(thor_switcher_trace_arm(1, now - 951 * NSEC_PER_MSEC) == EINVAL);
    assert(gSwitcherCueCount == 0 && allocs == 0 && schedules == 0);
    assert(receipts.back().find("state=invalid") != std::string::npos);

    allocationFail = true;
    assert(thor_switcher_trace_arm(1, now - 2000) == ENOMEM);
    assert(gSwitcherCueCount == 0 && allocs == 1 && schedules == 0);
    assert(receipts.back().find("state=allocation-failed") != std::string::npos);
    allocationFail = false;

    assert(thor_switcher_trace_arm(1, now - 2000) == 0);
    assert(gSwitcherTraceStart == now && gSwitcherHardEnd == now + 8 * NSEC_PER_SEC);
    assert(gSwitcherCueCount == 1 && gSwitcherCues[0].phase == 1);
    assert(gSwitcherTraceEnd == now + 950 * NSEC_PER_MSEC && lastDeadline == gSwitcherTraceEnd);
    assert(receipts.back().find("phase=1 state=first user_us=999998 kernel_us=1000000") != std::string::npos);

    now += 60 * NSEC_PER_MSEC;
    assert(thor_switcher_trace_arm(2, now - 1000) == 0);
    assert(gSwitcherCueCount == 2 && gSwitcherCues[1].phase == 2);
    assert(allocs == 2 && schedules == 2);
    assert(receipts.back().find("phase=2 state=recorded user_us=1059999 kernel_us=1060000") != std::string::npos);

    gSwitcherCueCount = kSwitcherCueLimit;
    assert(thor_switcher_trace_arm(2, now - 1000) == 0);
    assert(gSwitcherLostCues == 1 && schedules == 2);
    assert(receipts.back().find("state=full") != std::string::npos);

    now = gSwitcherHardEnd - 1;
    assert(thor_switcher_trace_arm(2, now - 1000) == 0);
    assert(lastDeadline == gSwitcherHardEnd && schedules == 3);
    now = gSwitcherHardEnd;
    assert(thor_switcher_trace_arm(2, now - 1000) == 0);
    assert(receipts.back().find("state=expired") != std::string::npos);

    gSwitcherTraceSealed = true;
    assert(thor_switcher_trace_arm(2, now - 1000) == 0);
    assert(receipts.back().find("state=sealed") != std::string::npos);
    assert(gSwitcherCueCount == kSwitcherCueLimit && gSwitcherLostCues == 2 && schedules == 3);
    for (unsigned i = 0; i < 120; ++i) {
        assert(thor_switcher_trace_arm(2, now) == 0);
        assert(thor_switcher_trace_arm(1, 0) == EINVAL);
    }
    assert(receipts.size() == kSwitcherCueLimit + 8);
    assert(schedules == 3 && allocs == 2);
    puts("PASS first/repeated/full/sealed/expired/invalid/allocation-failed receipts, hard deadline, off-lock logging and 96+8 bounds");
}
