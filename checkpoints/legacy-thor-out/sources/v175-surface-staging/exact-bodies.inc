static MiniIOSurface *
surfaceDropHolder(MiniIOSurface * s)
{
	if (--s->holders != 0) {
		return nullptr;
	}
	gSurfaceTable[s->sid] = NULL;
	gSurfaceCount--;
	gSurfaceBytes -= s->info.allocSize;
	surfaceAccountMemory(s, false);
	return s;
}

static void
surfaceUnhold(MiniIOSurface * s)
{
	if (auto * retired = surfaceDropHolder(s)) {
		retired->release();
	}
}

void
MiniIOSurfaceDrop(MiniIOSurface * s)
{
	if (s == NULL) {
		return;
	}
	IOLockLock(gSurfaceLock);
	MiniIOSurface * retired = surfaceDropHolder(s);
	IOLockUnlock(gSurfaceLock);
	/* A final free may unmap or complete large descriptors. Keep it out
	 * of the registry lock used by scanout and GPU writer retirement. */
	if (retired != nullptr) {
		retired->release();
	}
}

IOReturn
IOSurfaceRootUserClient::clientClose(void)
{
	closeSurfaces();
	if (!isInactive()) {
		terminate();
	}
	return kIOReturnSuccess;
}

static void
removeRefUsage(const struct minisurf_client_ref &ref)
{
	auto *surface = ref.surface;
	for (unsigned c = 0; c < 2; c++) {
		surface->useCount[c] -= ref.use[c];
	}
	surface->shared()->useCount = (uint64_t) surface->useCount[1] << 32 | surface->useCount[0];
}

static void
detachRefHolder(const struct minisurf_client_ref &ref)
{
	if (!surfaceDropHolder(ref.surface)) {
		ref.surface->retain();
	}
}

static void
releaseDetachedRef(struct minisurf_client_ref &ref)
{
	OSSafeReleaseNULL(ref.map);
	OSSafeReleaseNULL(ref.pixelMap);
	ref.surface->release();
}

void
IOSurfaceRootUserClient::closeSurfaces(void)
{
	if (!gSurfaceLock) {
		return;
	}
	const uint64_t began = mach_absolute_time();
	IOLockLock(gSurfaceLock);
	if (fClosing) {
		IOLockUnlock(gSurfaceLock);
		return;
	}
	fClosing = true;
	auto *refs = fRefs;
	const uint32_t count = fRefCount, capacity = fRefCapacity;
	fRefs = NULL;
	fRefCount = fRefCapacity = 0;
	const unsigned gpuHolds = poisonGpuHolds();
	for (uint32_t i = 0; i < count; ++i) {
		removeRefUsage(refs[i]);
		detachRefHolder(refs[i]);
	}
	IOLockUnlock(gSurfaceLock);

	static unsigned receipts;
	const bool report = (count || gpuHolds) &&
	    __atomic_load_n(&receipts, __ATOMIC_RELAXED) < 32 &&
	    __atomic_fetch_add(&receipts, 1u, __ATOMIC_RELAXED) < 32;
	const int caller = report ? proc_selfpid() : 0;
	if (report) {
		IOLog("PONG IOSURFACE V175 CLOSE: phase=begin caller_pid=%d refs=%u gpu_holds=%u\n",
		    caller, count, gpuHolds);
	}
	/* fClosing prevents GPU handoff from accessing these slots. They now
	 * contain only retired table references, which can be freed unlocked. */
	for (auto &hold : fGpuHolds) {
		OSSafeReleaseNULL(hold.surface);
	}
	for (uint32_t i = count; i != 0; --i) {
		releaseDetachedRef(refs[i - 1]);
	}
	if (refs) {
		IODelete(refs, struct minisurf_client_ref, capacity);
	}
	if (report) {
		uint64_t nanos;
		absolutetime_to_nanoseconds(mach_absolute_time() - began, &nanos);
		IOLog("PONG IOSURFACE V175 CLOSE: phase=end caller_pid=%d refs=%u gpu_holds=%u elapsed_us=%llu\n",
		    caller, count, gpuHolds, static_cast<unsigned long long>(nanos / 1000));
	}
}

void
IOSurfaceRootUserClient::free(void)
{
	closeSurfaces();
	OSSafeReleaseNULL(fCoreVideoKeys);
	IOUserClient::free();
}

struct minisurf_client_ref *
IOSurfaceRootUserClient::findRef(uint32_t sid, bool detached)
{
	for (uint32_t i = 0; i < fRefCount; i++) {
		if (fRefs[i].surface->sid == sid && fRefs[i].detached == detached) {
			return &fRefs[i];
		}
	}
	return NULL;
}

struct minisurf_client_ref
IOSurfaceRootUserClient::takeRef(struct minisurf_client_ref *ref)
{
	auto detached = *ref;
	removeRefUsage(detached);
	auto *last = &fRefs[--fRefCount];
	if (ref != last) {
		*ref = *last;
	}
	*last = {};
	return detached;
}

void
IOSurfaceRootUserClient::dropRef(struct minisurf_client_ref *ref)
{
	auto detached = takeRef(ref);
	OSSafeReleaseNULL(detached.map);
	OSSafeReleaseNULL(detached.pixelMap);
	surfaceUnhold(detached.surface);
}

unsigned
IOSurfaceRootUserClient::poisonGpuHolds(void)
{
	unsigned count = 0;
	for (auto &hold : fGpuHolds) {
		if (!hold.surface) {
			continue;
		}
		auto *surface = hold.surface;
		surface->gpuFailed = true;
		surface->gpuWriters -= hold.writers;
		IOLockWakeup(gSurfaceLock, surface, false);
		hold.surface = surfaceDropHolder(surface);
		hold.writers = 0;
		++count;
	}
	return count;
}

IOReturn
IOSurfaceRootUserClient::trapRelease(void * p1, void * p2, void * p3, void * p4, void * p5, void * p6)
{
	struct minisurf_client_ref * ref;
	uint32_t sid = (uint32_t) (uintptr_t) p1;

	IOLockLock(gSurfaceLock);
	ref = findRef(sid, true);
	if (ref == NULL) {
		ref = findRef(sid, false);
	}
	struct minisurf_client_ref detached = {};
	if (ref != NULL) {
		detached = takeRef(ref);
		detachRefHolder(detached);
	}
	IOLockUnlock(gSurfaceLock);
	if (detached.surface == NULL) {
		return kIOReturnNotFound;
	}
	releaseDetachedRef(detached);
	return kIOReturnSuccess;
}
