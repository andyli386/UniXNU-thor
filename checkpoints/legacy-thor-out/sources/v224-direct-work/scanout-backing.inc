// The DPU inherits a 32-bit source address and one fixed row pitch from firmware.
// Query the wired pixel descriptor directly. A GPU VA or a contiguous kernel VA
// says nothing about the DPU identity stream. There are no MMIO operations here.
static const char *
thorScanoutBacking(IOMemoryDescriptor *memory, uint64_t offset, uint32_t width,
    uint32_t height, uint32_t pitch, uint64_t &linear)
{
	linear = 0;
	const uint64_t rowBytes = static_cast<uint64_t>(width) * 4;
	if (!memory || !width || !height || rowBytes > pitch) return "invalid-layout";
	const uint64_t bytes = static_cast<uint64_t>(height - 1) * pitch + rowBytes;
	if (offset > memory->getLength() || bytes > memory->getLength() - offset) return "out-of-bounds";

	uint64_t first = 0;
	for (unsigned i = 0; i < 8; ++i) {
		IOByteCount available = 0;
		const uint64_t address = memory->getPhysicalSegment(offset + linear, &available, kIOMemoryMapperNone);
		if (!address || !available) return "unresolved";
		if (linear && address != first + linear) return "fragmented";
		if (!linear) first = address;
		if (first > UINT32_MAX || bytes - 1 > UINT32_MAX - first) return "outside-32bit";
		const uint64_t left = bytes - linear;
		linear += available < left ? available : left;
		if (linear == bytes) return "linear-32bit";
	}
	return "segment-limit";
}

static void
thorRecordScanoutBacking(MiniIOSurface *surface, uint32_t width, uint32_t height, uint32_t panelPitch)
{
	// Only the presenter calls here, outside fLock and after the display read
	// hold. Its existing swap reference retains the prepared pixel descriptor.
	static uint32_t sampled[4];
	static unsigned count;
	if (count == sizeof(sampled) / sizeof(sampled[0])) return;
	for (unsigned i = 0; i < count; ++i) {
		if (sampled[i] == surface->sid) return;
	}
	sampled[count++] = surface->sid;
	IOMemoryDescriptor *memory = surface->client ? surface->client : surface->memory;
	const uint64_t offset = static_cast<uint64_t>(surface->info.offset) + (surface->client ? 0 : PAGE_SIZE);
	uint64_t linear = 0;
	const char *state = thorScanoutBacking(memory, offset, width, height, surface->info.bytesPerRow, linear);
	IOLog("THOR SCANOUT BACKING V224: sid=%u wrapped=%u pitch=%u panel_pitch=%u state=%s linear_bytes=%llu\n",
	    surface->sid, surface->client ? 1u : 0u, surface->info.bytesPerRow, panelPitch, state, linear);
}
