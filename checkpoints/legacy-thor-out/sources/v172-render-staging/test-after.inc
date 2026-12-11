IOReturn IOMobileFramebuffer::waitSwap(uint32_t id,uint32_t flags,uint64_t timeout)
{
#if XNU_PONG_ADRENO_PLATFORM
    const uint64_t began = mach_absolute_time();
    const uint32_t requested = id;
#endif
    uint64_t deadline;
    clock_interval_to_deadline((uint32_t)(timeout && timeout<1000?timeout:1000),kMillisecondScale,&deadline);
    IOReturn result = kIOReturnSuccess;
    IOLockLock(fSwapLock);
    const bool hasTarget = id != 0 || fSwapsWaiting != 0;
    if (!id && hasTarget) {
        const unsigned last=(fSwapFirst+fSwapsWaiting-1)%SWAP_QUEUE;
        id=swapWord(fSwap[last],SWAP_ID);
    }
    if (hasTarget) {
        while (fRetired[id%64].id != id) {
            if (flags & 0x80000000u) {
                result = kIOReturnBusy;
                break;
            }
            /* The presenter can retire this ID before sleep reacquires fSwapLock. */
            if (IOLockSleepDeadline(fSwapLock, &fSwapsWaiting, deadline, THREAD_ABORTSAFE) != THREAD_AWAKENED &&
                fRetired[id%64].id != id) {
                result = kIOReturnTimeout;
                break;
            }
        }
        if (result == kIOReturnSuccess) {
            result = fRetired[id%64].result;
        }
    }
#if XNU_PONG_ADRENO_PLATFORM
    const uint32_t slotID = fRetired[id%64].id;
    const unsigned queued = fSwapsWaiting;
#endif
    IOLockUnlock(fSwapLock);
#if XNU_PONG_ADRENO_PLATFORM
    const uint64_t elapsed = micros(mach_absolute_time() - began);
    if (elapsed >= kSlowDisplayUs &&
        __atomic_fetch_add(&gSlowSwapWaitReceipts, 1, __ATOMIC_RELAXED) < kDisplayReceiptLimit) {
        IOLog("PONG SWAP WAIT: at_us=%llu elapsed_us=%llu requested=%u id=%u flags=%#x "
            "slot_id=%u queued=%u result=%#x\n", micros(began), elapsed, requested, id,
            flags, slotID, queued, static_cast<unsigned>(result));
    }
#endif
    return result;
}

static void
surfaceHold(MiniIOSurface * s)
{
	s->holders++;
}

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

MiniIOSurface *
MiniIOSurfaceCopy(uint32_t sid)
{
	MiniIOSurface * s = NULL;

	if (gSurfaceLock == NULL || sid == 0 || sid >= MINISURF_TABLE_SIZE) {
		return NULL;
	}
	IOLockLock(gSurfaceLock);
	s = gSurfaceTable[sid];
	if (s != NULL) {
		surfaceHold(s);
	}
	IOLockUnlock(gSurfaceLock);
	return s;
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
