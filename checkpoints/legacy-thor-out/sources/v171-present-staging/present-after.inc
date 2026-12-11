IOReturn
IOMobileFramebuffer::present(const uint8_t * swap)
{
	AbsoluteTime deadline;

	uint64_t now = mach_absolute_time(), period, pause;

	/* (a frame that is late on the panel was late here already, or it was not: for telling whose it is) */
	nanoseconds_to_absolutetime(NSEC_PER_SEC / fRefreshHz * 5 / 4, &period);
	nanoseconds_to_absolutetime(FRAME_PAUSE * NSEC_PER_MSEC, &pause);
	clock_interval_to_deadline(SWAP_HELD_MS, kMillisecondScale, &deadline);
	if (gTouchLat) {
		IOLog("tl: s %u at %llu\n", swapWord(swap, SWAP_ID), micros(now));
	}
	/* Retaining a surface may wait behind unrelated IOSurface teardown.
	 * Keep that wait out of the queue lock so the presenter can retire
	 * queued work and other callers can observe its progress. */
	MiniIOSurface *surfaces[SWAP_LAYERS];
	for (unsigned layer = 0; layer < SWAP_LAYERS; layer++) {
		const uint32_t sid = swapWord(swap, SWAP_SURFACE(layer));
		surfaces[layer] = sid ? MiniIOSurfaceCopy(sid) : nullptr;
	}
	IOLockLock(fSwapLock);
	fStatSwapsLate += fSwapTime != 0 && now - fSwapTime > period && now - fSwapTime < pause;
	fSwapTime = now;
	fStatHeld += fSwapsWaiting >= swapQueue();
	while (fSwapsWaiting >= swapQueue()) {
		if (IOLockSleepDeadline(fSwapLock, &fSwapsWaiting, deadline, THREAD_UNINT) == THREAD_TIMED_OUT &&
		    fSwapsWaiting >= swapQueue()) {
			fStatLost++;                    /* (the GPU has stopped answering: the frame before is waiting for it) */
			IOLockUnlock(fSwapLock);
			for (auto *surface : surfaces) {
				MiniIOSurfaceDrop(surface);
			}
			return kIOReturnTimeout;
		}
	}
	unsigned slot = (fSwapFirst + fSwapsWaiting) % SWAP_QUEUE;

	proc_selfname(fSwapWho[slot], sizeof(fSwapWho[slot]));
	fSwapWhoPid[slot] = proc_selfpid();
	memcpy(fSwap[slot], swap, SWAP_SIZE);
	memcpy(fSwapSurfaces[slot], surfaces, sizeof(surfaces));
	fSwapEnqueued[slot] = mach_absolute_time();
#if XNU_PONG_ADRENO_PLATFORM
	if (fThorRetainedCadence && fSwapSurfaces[slot][0] && strcmp(fSwapWho[slot], "backboardd") == 0) {
		__atomic_fetch_add(&gThorFrameEnqueues, 1, __ATOMIC_RELAXED);
	}
#endif
	fSwapsWaiting++;
	IOLockWakeup(fSwapLock, fSwap, true);
	IOLockUnlock(fSwapLock);
	return kIOReturnSuccess;
}

