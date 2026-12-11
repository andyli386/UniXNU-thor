// Low word identifies the Photos process which is presently foreground.
// The high word timestamps its role change in monotonic milliseconds.
static uint64_t gThorPhotosRole;
extern "C" void
thor_photos_role_observed(uint32_t pid, bool foreground, uint64_t nowUs)
{
	if (!pid) return;
	const uint32_t ms = static_cast<uint32_t>(nowUs / 1000);
	uint64_t old = __atomic_load_n(&gThorPhotosRole, __ATOMIC_ACQUIRE);
	for (;;) {
		const uint32_t previousPid = static_cast<uint32_t>(old);
		if ((foreground && previousPid == pid) || (!foreground && previousPid != pid)) return;
		if (old && static_cast<int32_t>(ms - static_cast<uint32_t>(old >> 32)) < 0) return;
		const uint64_t next = (static_cast<uint64_t>(ms) << 32) | (foreground ? pid : 0);
		if (__atomic_compare_exchange_n(&gThorPhotosRole, &old, next, false,
		    __ATOMIC_RELEASE, __ATOMIC_ACQUIRE)) return;
	}
}

struct ThorPhotosSampleBudget {
	uint64_t lastRole = 0;
	unsigned activations = 0, frames = 0;

	unsigned select(uint64_t role, uint64_t enqueuedUs, uint64_t readyUs)
	{
		if (!static_cast<uint32_t>(role)) return 0;
		const uint32_t since = static_cast<uint32_t>(role >> 32);
		// Exclude swaps submitted before focus, including its ambiguous first millisecond.
		const int queuedMs = static_cast<int32_t>(static_cast<uint32_t>(enqueuedUs/1000) - since);
		const int readyMs = static_cast<int32_t>(static_cast<uint32_t>(readyUs/1000) - since);
		if (queuedMs <= 0 || readyMs < queuedMs || readyMs > 2500) return 0;
		if (role != lastRole) {
			if (activations >= 6) return 0;
			++activations;
			lastRole = role;
			frames = 0;
		}
		if (frames >= 64) return 0;
		++frames;
		return frames <= 4 || frames % 8 == 0 ? frames : 0;
	}
};

struct ThorPhotosTopSample {
	static constexpr unsigned Rows = 6, Cols = 8;
	uint32_t before[Rows * Cols];
	uint32_t changed = 0, mismatch = 0, seedBefore = 0, seedAfter = 0;

	// Read 48 aligned, visible BGRA pixels from normal framebuffer memory.
	// Only equality counts leave this function's caller, never pixels or hashes.
	void observe(const uint8_t *src, uint32_t srcStride, const uint8_t *dst, uint32_t dstStride)
	{
		constexpr uint32_t rows[Rows] = {0, 7, 31, 63, 127, 255};
		for (unsigned i = 0; i < Rows; ++i) {
			for (unsigned j = 0; j < Cols; ++j) {
				const uint32_t x = 48 + j * 192;
				const uint32_t rgb = *reinterpret_cast<const volatile uint32_t *>(
				    src + static_cast<size_t>(rows[i]) * srcStride + 4 * x) & 0xffffffu;
				if (dst) {
					const uint32_t visible = *reinterpret_cast<const volatile uint32_t *>(
					    dst + static_cast<size_t>(rows[i]) * dstStride + 4 * x) & 0xffffffu;
					changed += rgb != before[i*Cols+j];
					mismatch += rgb != visible;
				} else {
					before[i*Cols+j] = rgb;
				}
			}
		}
	}
};
