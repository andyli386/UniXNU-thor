// The probe thread owns these read-only mappings until the retained display
// stops. Keep runtime MMIO off the presenter, even when the swap queue is stuck.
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

static void
thorObserveScanout(const ThorDpuMappings &map, IOService *display)
{
	uint64_t last = 0;
	while (!display->isInactive()) {
		const uint64_t now = mach_absolute_time();
		const uint64_t touch = pong_touch_last_event_time();
		const bool recent = touch && touch <= now && thorSwitcherMicros(now - touch) < 3000000;
		if (!last || recent || thorSwitcherMicros(now - last) >= 10000000) {
			last = now;
			ThorScanoutSnapshot sample = {};
			const char *state = thorScanoutSnapshot(map, sample);
			const uint64_t presenter = __atomic_load_n(&gThorPresentStamp, __ATOMIC_ACQUIRE);
			const uint64_t enqueued = __atomic_load_n(&gThorFrameEnqueues, __ATOMIC_RELAXED);
			const uint64_t written = __atomic_load_n(&gThorFrameWritebacks, __ATOMIC_RELAXED);
			// Counters are raw hardware observations. Neither the INTF counter
			// nor the programmed VIG addresses acknowledge an individual swap.
			IOLog("THOR SCANOUT V187: at_us=%llu touch_us=%llu state=%s "
			    "active=%#x fetch=%#x flush=%#x src=%#x/%#x auto=%#x frame=%u te=%#x "
			    "swap=%u phase=%u enqueued=%llu written=%llu\n",
			    thorSwitcherMicros(now), thorSwitcherMicros(touch), state,
			    sample.active, sample.fetch, sample.flush, sample.source[0], sample.source[1],
			    sample.config, sample.frame, sample.tear, static_cast<uint32_t>(presenter >> 32),
			    static_cast<unsigned>(presenter & 0xffu), static_cast<unsigned long long>(enqueued),
			    static_cast<unsigned long long>(written));
		}
		IOSleep(500);
	}
}

