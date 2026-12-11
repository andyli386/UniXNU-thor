
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

using thread_call_t = void *;
using thread_call_param_t = void *;
static uint64_t nowUs, touchUs;
static uint64_t gThorFrameEnqueues, gThorFrameWritebacks;
static unsigned scheduled;
static std::vector<std::string> receipts;
static constexpr unsigned kMillisecondScale = 1000;
static uint64_t mach_absolute_time() { return nowUs; }
static uint64_t pong_touch_last_event_time() { return touchUs; }
static unsigned long long thorSwitcherMicros(uint64_t t) { return t; }
static void clock_interval_to_deadline(unsigned count, unsigned unit, uint64_t *deadline) {
    *deadline = nowUs + count * unit;
}
static void thread_call_enter_delayed(thread_call_t, uint64_t deadline) {
    assert(deadline == nowUs + 500000);
    ++scheduled;
}
static void IOLog(const char *, ...) __attribute__((__format__(__printf__, 1, 2)));
static void IOLog(const char *format, ...) {
    char message[512];
    va_list args;
    va_start(args, format);
    vsnprintf(message, sizeof(message), format, args);
    va_end(args);
    receipts.emplace_back(message);
}
/* The presenter owns the sequence and swap ID. Publish both with the phase
 * in one atomic word so the observer never needs a framebuffer or surface lock. */
enum class ThorPresentPhase : uint8_t {
	QueueLock = 1, Idle, DeferredClear, SurfaceReader, Pace, PanelLock, Compose,
	HelperLock, ParallelRows, JoinHelpers, Finish, ReleaseReaders, Retire, DropSurfaces,
};

static uint32_t gThorPresentSwap, gThorPresentSequence;
static uint64_t gThorPresentStamp, gThorPresentIdleAt, gThorPresentIngress;
static uint32_t gThorPresentHelperMask;
static thread_call_t gThorPresentWatchCall;

static void
thorPresentStage(ThorPresentPhase phase)
{
	if (phase == ThorPresentPhase::Idle) {
		__atomic_store_n(&gThorPresentIdleAt, mach_absolute_time(), __ATOMIC_RELAXED);
	}
	const uint64_t stamp = (static_cast<uint64_t>(gThorPresentSwap) << 32) |
	    ((++gThorPresentSequence & 0xffffffu) << 8) | static_cast<uint8_t>(phase);
	__atomic_store_n(&gThorPresentStamp, stamp, __ATOMIC_RELEASE);
}

static void
thorPresentWatch(thread_call_param_t, thread_call_param_t)
{
	static uint64_t observed, observedAt, reported;
	static unsigned activeReceipts, idleReceipts;
	const uint64_t now = mach_absolute_time();
	const uint64_t stamp = __atomic_load_n(&gThorPresentStamp, __ATOMIC_ACQUIRE);
	if (stamp != observed) {
		observed = stamp;
		observedAt = now;
	}

	static constexpr const char *phases[] = {
		"unknown", "queue-lock", "queue-idle", "deferred-clear", "surface-reader",
		"pace", "panel-lock", "compose", "helper-lock", "parallel-rows",
		"join-helpers", "finish", "release-readers", "retire", "drop-surfaces",
	};
	static_assert(sizeof(phases) / sizeof(phases[0]) ==
	    static_cast<unsigned>(ThorPresentPhase::DropSurfaces) + 1, "presenter phases");
	const unsigned phase = stamp & 0xffu;
	const bool idle = phase == static_cast<unsigned>(ThorPresentPhase::Idle);
	const uint64_t touch = pong_touch_last_event_time();
	const uint64_t observedUs = thorSwitcherMicros(now - observedAt);
	const bool worthReporting = idle ?
	    (idleReceipts < 8 && touch > __atomic_load_n(&gThorPresentIdleAt, __ATOMIC_RELAXED)) :
	    activeReceipts < 16;
	if (stamp && stamp != reported && observedUs >= 400000 && worthReporting &&
	    stamp == __atomic_load_n(&gThorPresentStamp, __ATOMIC_ACQUIRE)) {
		reported = stamp;
		if (idle) {
			++idleReceipts;
		} else {
			++activeReceipts;
		}
		IOLog("PONG FB V181 WATCH: phase=%s swap=%u observed_us=%llu sample_us=%llu "
		    "touch_us=%llu ingress_us=%llu enqueues=%llu writebacks=%llu helpers=%#x\n",
		    phases[phase], static_cast<uint32_t>(stamp >> 32),
		    static_cast<unsigned long long>(observedUs), thorSwitcherMicros(now),
		    thorSwitcherMicros(touch),
		    thorSwitcherMicros(__atomic_load_n(&gThorPresentIngress, __ATOMIC_RELAXED)),
		    static_cast<unsigned long long>(__atomic_load_n(&gThorFrameEnqueues, __ATOMIC_RELAXED)),
		    static_cast<unsigned long long>(__atomic_load_n(&gThorFrameWritebacks, __ATOMIC_RELAXED)),
		    __atomic_load_n(&gThorPresentHelperMask, __ATOMIC_RELAXED));
	}

	if (activeReceipts < 16 || idleReceipts < 8) {
		uint64_t deadline;
		clock_interval_to_deadline(500, kMillisecondScale, &deadline);
		thread_call_enter_delayed(gThorPresentWatchCall, deadline);
	}
}


static void sample(uint64_t advance) {
    nowUs += advance;
    thorPresentWatch(nullptr, nullptr);
}

int main() {
    sample(500000);
    assert(receipts.empty());
    gThorPresentSwap = 2686;
    thorPresentStage(ThorPresentPhase::SurfaceReader);
    sample(500000);
    thorPresentStage(ThorPresentPhase::JoinHelpers);
    gThorPresentHelperMask = 0x2;
    sample(100000);
    sample(300000);
    assert(receipts.empty());
    sample(200000);
    assert(receipts.size() == 1);
    assert(receipts.back().find("phase=join-helpers swap=2686 observed_us=500000") != std::string::npos);
    assert(receipts.back().find("helpers=0x2") != std::string::npos);
    sample(500000);
    assert(receipts.size() == 1);

    touchUs = nowUs - 1;
    thorPresentStage(ThorPresentPhase::Idle);
    sample(500000);
    sample(500000);
    assert(receipts.size() == 1);
    touchUs = nowUs - 1;
    gThorPresentIngress = 13000;
    gThorFrameEnqueues = 2700;
    gThorFrameWritebacks = 2699;
    gThorPresentHelperMask = 0;
    sample(500000);
    assert(receipts.size() == 2);
    assert(receipts.back().find("phase=queue-idle swap=2686") != std::string::npos);
    assert(receipts.back().find("ingress_us=13000 enqueues=2700 writebacks=2699 helpers=0") != std::string::npos);

    for (unsigned i = 0; i < 16; ++i) {
        ++gThorPresentSwap;
        thorPresentStage(ThorPresentPhase::PanelLock);
        sample(500000);
        sample(500000);
    }
    assert(receipts.size() == 17);
    for (unsigned i = 0; i < 8; ++i) {
        thorPresentStage(ThorPresentPhase::Idle);
        sample(500000);
        touchUs = nowUs;
        sample(500000);
    }
    assert(receipts.size() == 24);
    const unsigned finalScheduled = scheduled;
    sample(500000);
    assert(scheduled == finalScheduled);
    puts("PASS progress suppression, persistent stage, helper mask, idle input and 16+8 budget");
}
