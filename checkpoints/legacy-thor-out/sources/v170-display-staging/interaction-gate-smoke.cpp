
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>

using vm_offset_t = uintptr_t;
static constexpr uint64_t NSEC_PER_MSEC = 1000000;
static constexpr uint64_t NSEC_PER_SEC = 1000000000;
static constexpr uint32_t kThorRefreshEachTe = 0x80000001;
static constexpr vm_offset_t kThorIntfAutorefresh = 0x2b4, kThorIntfFrameCount = 0x20;
static constexpr vm_offset_t kThorIntfOffset[] = {0x100};
static uint64_t gThorFrameEnqueues, gThorFrameWritebacks, now;
static int boot_arg, polls, windows, mmio, routes, locks, receipts, samples, phase_reports;

struct ThorDpuMappings { vm_offset_t mdss; };
struct IOLock {};
struct ThorDpuPhaseAudit {
  const ThorDpuMappings *map;
  uint64_t framebuffer, next;
  unsigned count, missed;
  void report(unsigned number) {
    assert(number == 1);
    assert(map == nullptr);
    ++phase_reports;
  }
};
static ThorDpuPhaseAudit *observer;

static bool PE_parse_boot_argn(const char *key, uint32_t *value, unsigned size) {
  assert(!std::strcmp(key, "thor_dpu_interaction") && size == sizeof(*value));
  if (boot_arg < 0) return false;
  *value = boot_arg;
  return true;
}
static void thorDpuMarker(const char *message) {
  assert(std::strstr(message, "THOR DPU INTERACTION disabled"));
  ++receipts;
}
static void clock_interval_to_deadline(uint64_t value, uint64_t unit, uint64_t *out) {
  *out = now + value * unit;
}
static void IOSleep(unsigned milliseconds) {
  if (milliseconds == 750) {
    ++windows;
    assert(observer->map != nullptr);
  } else {
    assert(milliseconds == 200);
    ++polls;
  }
  now += milliseconds * NSEC_PER_MSEC;
}
static uint64_t pong_touch_last_event_time() { return 190 * NSEC_PER_MSEC; }
static uint64_t mach_absolute_time() { return now; }
static void absolutetime_to_nanoseconds(uint64_t time, uint64_t *out) { *out = time; }
static bool thorDpuRefreshRouteMatches(const ThorDpuMappings &, uint64_t) {
  ++routes;
  return true;
}
static uint32_t thorDpuRead(vm_offset_t address) {
  ++mmio;
  return address == kThorIntfOffset[0] + kThorIntfAutorefresh ? kThorRefreshEachTe : 0;
}
static void IOLockLock(IOLock *) { ++locks; }
static void IOLockUnlock(IOLock *) { --locks; }
static void IOLog(const char *format, ...) {
  assert(std::strstr(format, "touch_us"));
  ++samples;
}
static void
thorDpuInteractionAudit(const ThorDpuMappings &map, uint64_t framebuffer,
    IOLock *lock, ThorDpuPhaseAudit *phase)
{
	uint32_t enabled = 0;
	(void) PE_parse_boot_argn("thor_dpu_interaction", &enabled, sizeof(enabled));
	if (!enabled) {
		thorDpuMarker("THOR DPU INTERACTION disabled (opt in: thor_dpu_interaction=1)\n");
		return;
	}

	uint64_t deadline, cooldown = 0;
	clock_interval_to_deadline(20 * 60, NSEC_PER_SEC, &deadline);
	const vm_offset_t intf = map.mdss + kThorIntfOffset[0];
	for (unsigned samples = 0; samples < 8 && mach_absolute_time() < deadline;) {
		IOSleep(200);
		const uint64_t touch = pong_touch_last_event_time();
		const uint64_t now = mach_absolute_time();
		if (!touch || touch > now || now < cooldown) continue;
		uint64_t touchAge;
		absolutetime_to_nanoseconds(now - touch, &touchAge);
		if (touchAge > 300 * NSEC_PER_MSEC) continue;
		clock_interval_to_deadline(10, NSEC_PER_SEC, &cooldown);
		++samples;
		if (!thorDpuRefreshRouteMatches(map, framebuffer)) {
			IOLog("THOR DPU INTERACTION: sample=%u skip guard\n", samples);
			continue;
		}
		const uint32_t configStart = thorDpuRead(intf + kThorIntfAutorefresh);
		const uint32_t countStart = thorDpuRead(intf + kThorIntfFrameCount);
		const uint64_t enqueues = __atomic_load_n(&gThorFrameEnqueues, __ATOMIC_RELAXED);
		const uint64_t writebacks = __atomic_load_n(&gThorFrameWritebacks, __ATOMIC_RELAXED);
		const uint64_t start = mach_absolute_time();
		const bool measurePhase = phase && configStart == kThorRefreshEachTe;
		if (measurePhase) {
			IOLockLock(lock);
			phase->framebuffer = framebuffer;
			phase->count = phase->missed = 0;
			phase->next = 0;
			phase->map = &map;
			IOLockUnlock(lock);
		}
		IOSleep(750);
		if (measurePhase) {
			IOLockLock(lock);
			phase->map = nullptr;
			IOLockUnlock(lock);
		}
		if (!thorDpuRefreshRouteMatches(map, framebuffer)) {
			IOLog("THOR DPU INTERACTION: sample=%u skip route or clocks changed\n", samples);
			continue;
		}
		const uint32_t configEnd = thorDpuRead(intf + kThorIntfAutorefresh);
		const uint32_t countEnd = thorDpuRead(intf + kThorIntfFrameCount);
		const uint64_t enqueueDelta = __atomic_load_n(&gThorFrameEnqueues, __ATOMIC_RELAXED) - enqueues;
		const uint64_t writebackDelta = __atomic_load_n(&gThorFrameWritebacks, __ATOMIC_RELAXED) - writebacks;
		const uint64_t end = mach_absolute_time();
		uint64_t touchNs, startNs, elapsedNs;
		absolutetime_to_nanoseconds(touch, &touchNs);
		absolutetime_to_nanoseconds(start, &startNs);
		absolutetime_to_nanoseconds(end - start, &elapsedNs);
		IOLog("THOR DPU INTERACTION: sample=%u touch_us=%llu start_us=%llu elapsed_us=%llu "
		    "frames=%u delta=%u enqueued=%llu written=%llu auto_before=%#x auto_after=%#x\n",
		    samples, touchNs / 1000, startNs / 1000, elapsedNs / 1000,
		    countEnd, countEnd - countStart, enqueueDelta, writebackDelta, configStart, configEnd);
		if (measurePhase) phase->report(samples);
	}
}

int main() {
  const ThorDpuMappings mapping {};
  IOLock lock {};
  ThorDpuPhaseAudit phase {};
  observer = &phase;
  for (int option = -1; option <= 0; ++option) {
    boot_arg = option;
    int previous_receipts = receipts;
    thorDpuInteractionAudit(mapping, 0xb8000000, &lock, &phase);
    assert(receipts == previous_receipts + 1);
    assert(!polls && !windows && !mmio && !routes && !locks && !samples && !phase_reports);
    assert(phase.map == nullptr);
  }
  boot_arg = 1;
  thorDpuInteractionAudit(mapping, 0xb8000000, &lock, &phase);
  assert(receipts == 2 && polls > 0 && windows == 1 && mmio == 4 && routes == 2);
  assert(locks == 0 && samples == 1 && phase_reports == 1 && phase.map == nullptr);
  std::puts("PASS absent and zero skip all polling, MMIO and phase locking. Opt-in measures one window and clears its map.");
}
