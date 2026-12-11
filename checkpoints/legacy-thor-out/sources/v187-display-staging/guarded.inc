struct ThorScanoutSnapshot {
	uint32_t active, fetch, flush, source[2], config, frame, tear;
};

static const char *
thorScanoutSnapshot(const ThorDpuMappings &map, ThorScanoutSnapshot &s)
{
	if (!thorDpuClocksReady(map, false)) return "clock-gated";
	const vm_offset_t ctl = map.mdss + 0x16000;
	s.active = thorDpuRead(ctl + kThorCtlIntfActive);
	s.fetch = thorDpuRead(ctl + kThorCtlFetchActive);
	if (s.active != 0x2 || s.fetch != 0x30000) return "route-changed";

	const vm_offset_t intf = map.mdss + kThorIntfOffset[0];
	s.flush = thorDpuRead(ctl + 0x18);
	s.source[0] = thorDpuRead(map.mdss + kThorSsppOffset[0] + 0x14);
	s.source[1] = thorDpuRead(map.mdss + kThorSsppOffset[1] + 0x14);
	s.config = thorDpuRead(intf + kThorIntfAutorefresh);
	s.frame = thorDpuRead(intf + kThorIntfFrameCount);
	s.tear = thorDpuRead(intf + 0x298);
	return "sampled";
}

struct ThorScanoutRuntime {
	IOService &display;
	const uint64_t &powerEpoch;
};

static void
thorObserveScanout(const ThorDpuMappings &map, const ThorScanoutRuntime &runtime)
{
	uint64_t last = 0;
	uint64_t previousWritten = __atomic_load_n(&gThorFrameWritebacks, __ATOMIC_RELAXED);
	uint64_t previousPower = __atomic_load_n(&runtime.powerEpoch, __ATOMIC_ACQUIRE);
	while (!runtime.display.isInactive()) {
		const uint64_t now = mach_absolute_time();
		const uint64_t touch = pong_touch_last_event_time();
		const bool recent = touch && touch <= now && thorSwitcherMicros(now - touch) < 3000000;
		const uint64_t power = __atomic_load_n(&runtime.powerEpoch, __ATOMIC_ACQUIRE);
		const uint64_t written = __atomic_load_n(&gThorFrameWritebacks, __ATOMIC_RELAXED);
		if (!last || recent || thorSwitcherMicros(now - last) >= 10000000) {
			last = now;
			ThorScanoutSnapshot sample = {};
			const char *state = "idle-software";
			// Continuous scanout has no runtime PM lease. Only touch the
			// qualified hardware after recent input and new software writeback
			// in the same power epoch. Idle or stopped writers need no MMIO.
			if (recent) {
				if (power != previousPower) {
					state = "power-change";
				} else if (written == previousWritten) {
					state = "no-new-write";
				} else {
					state = thorScanoutSnapshot(map, sample);
					if (power != __atomic_load_n(&runtime.powerEpoch, __ATOMIC_ACQUIRE)) {
						sample = {};
						state = "power-raced";
					}
				}
			}
			const uint64_t presenter = __atomic_load_n(&gThorPresentStamp, __ATOMIC_ACQUIRE);
			const uint64_t enqueued = __atomic_load_n(&gThorFrameEnqueues, __ATOMIC_RELAXED);
			// Neither the INTF counter nor VIG addresses acknowledge a swap.
			IOLog("THOR SCANOUT V187: at_us=%llu touch_us=%llu state=%s "
			    "active=%#x fetch=%#x flush=%#x src=%#x/%#x auto=%#x frame=%u te=%#x "
			    "swap=%u phase=%u enqueued=%llu written=%llu\n",
			    thorSwitcherMicros(now), thorSwitcherMicros(touch), state,
			    sample.active, sample.fetch, sample.flush, sample.source[0], sample.source[1],
			    sample.config, sample.frame, sample.tear, static_cast<uint32_t>(presenter >> 32),
			    static_cast<unsigned>(presenter & 0xffu), static_cast<unsigned long long>(enqueued),
			    static_cast<unsigned long long>(written));
		}
		previousWritten = written;
		previousPower = power;
		IOSleep(500);
	}
}
