from pathlib import Path
from difflib import unified_diff
root=Path('../v223-unified/build-tree/.cache/xnu-work')
files=['MiniIOSurface.h','MiniIOSurface.cpp','MiniIOMobileFramebuffer.cpp']
a={f:(root/'iokit/Kernel'/f).read_text() for f in files}
b=a.copy()
def sub(f,old,new):
 assert b[f].count(old)==1,(f,old)
 b[f]=b[f].replace(old,new)
h,s,p=files
sub(h,'void            MiniIOSurfaceClearKept(void);','''void            MiniIOSurfaceClearKept(void);
void            MiniIOSurfaceClearKeptUntil(bool (*queued)(void *), void *context);''')
sub(s,'\tbool busy;\n\tuint64_t expires;', '\tbool busy;\n\tvm_size_t clearedBytes;   /* zeroed prefix of a pool-owned piece */\n\tuint64_t expires;')
sub(s,'static uint32_t         gSurfacesGivenAgain;', '''static uint64_t         gSurfaceClearDeadline;  /* protected by gSurfaceKeptLock */
static uint32_t         gSurfacesGivenAgain;''')
start=b[s].index('void\nMiniIOSurfaceClearKept(void)'); end=b[s].index('static void\nsurfaceMemoryClear(',start)
b[s]=b[s][:start]+'''/* The presenter can yield between 512 KiB chunks. A busy slot cannot be
 * taken or discarded. Call the queue predicate with no pool lock held. */
void
MiniIOSurfaceClearKeptUntil(bool (*queued)(void *), void *context)
{
	if (gSurfaceKeptLock == NULL) {
		return;
	}
	IOLockLock(gSurfaceKeptLock);
	for (auto &slot : gSurfaceKept) {
		IOBufferMemoryDescriptor *memory = slot.memory;
		if (memory == NULL || slot.clear || slot.busy) {
			continue;
		}
		slot.busy = true;
		vm_size_t offset = slot.clearedBytes;
		const vm_size_t start = offset, bytes = memory->getCapacity();
		IOLockUnlock(gSurfaceKeptLock);
		auto *pixels = static_cast<uint8_t *>(memory->getBytesNoCopy());
		while (offset < bytes) {
			if (queued && queued(context)) {
				break;
			}
			vm_size_t size = bytes - offset;
			if (queued && size > (512u << 10)) {
				size = 512u << 10;
			}
			bzero(pixels + offset, size);
			offset += size;
		}
		IOLockLock(gSurfaceKeptLock);
		slot.clearedBytes = offset;
		slot.clear = offset == bytes;
		slot.busy = false;
		if (!slot.clear) {
			static uint64_t yields, deferredBytes;
			const uint64_t n = ++yields;
			const uint64_t total = deferredBytes += bytes - offset;
			IOLockUnlock(gSurfaceKeptLock);
			if (n == 1 || (n & 127) == 0) {
				IOLog("THOR SURFACE RECLAIM V224: yields=%llu deferred_bytes=%llu last_prefix=%llu pass_bytes=%llu\\n",
				    (unsigned long long)n, (unsigned long long)total,
				    (unsigned long long)offset, (unsigned long long)(offset - start));
			}
			return;
		}
	}
	IOLockUnlock(gSurfaceKeptLock);
}

void
MiniIOSurfaceClearKept(void)
{
	MiniIOSurfaceClearKeptUntil(NULL, NULL);
}

/* New returns to the pool may bring a poll forward but must never
 * postpone the existing zeroing deadline during continuous presentation. */
static void
surfaceScheduleClear(unsigned delayMs)
{
	uint64_t deadline;
	clock_interval_to_deadline(delayMs, kMillisecondScale, &deadline);
	IOLockLock(gSurfaceKeptLock);
	if (!gSurfaceClearDeadline || deadline < gSurfaceClearDeadline) {
		gSurfaceClearDeadline = deadline;
		thread_call_enter_delayed(gSurfaceClearing, deadline);
	}
	IOLockUnlock(gSurfaceKeptLock);
}

'''+b[s][end:]
sub(s,'\tconst bool pressure = surfaceMemoryPressure();\n\tif (!pressure)', '\tIOLockLock(gSurfaceKeptLock);\n\tgSurfaceClearDeadline = 0;\n\tIOLockUnlock(gSurfaceKeptLock);\n\tconst bool pressure = surfaceMemoryPressure();\n\tif (!pressure)')
sub(s,'\t\tAbsoluteTime deadline;\n\t\tclock_interval_to_deadline(SURFACE_POOL_POLL_MS, kMillisecondScale, &deadline);\n\t\tthread_call_enter_delayed(gSurfaceClearing, deadline);','\t\tsurfaceScheduleClear(SURFACE_POOL_POLL_MS);')
sub(s,'\t\t\tAbsoluteTime deadline;\n\t\t\tclock_interval_to_deadline(SURFACE_CLEAR_MS, kMillisecondScale, &deadline);\n\t\t\tthread_call_enter_delayed(gSurfaceClearing, deadline);','\t\t\tsurfaceScheduleClear(SURFACE_CLEAR_MS);')
sub(p,'\t\tMiniIOSurfaceClearKept();               /* (the next frame is some milliseconds away) */','''#if XNU_PONG_ADRENO_PLATFORM
		if (fThorRetainedCadence) {
			MiniIOSurfaceClearKeptUntil([](void *context) {
				auto *self = static_cast<IOMobileFramebuffer *>(context);
				IOLockLock(self->fSwapLock);
				const bool queued = self->fSwapsWaiting != 0;
				IOLockUnlock(self->fSwapLock);
				return queued;
			}, this);
		} else
#endif
		{
			MiniIOSurfaceClearKept();
		}''')
sub(s, 'static uint32_t         gSurfacesGivenAgain;', 'static void surfaceScheduleClear(unsigned delayMs);\nstatic uint32_t         gSurfacesGivenAgain;')
sub(s, 'IOLockUnlock(gSurfaceKeptLock);\n\t\t\tif (n == 1', 'IOLockUnlock(gSurfaceKeptLock);\n\t\t\tsurfaceScheduleClear(SURFACE_CLEAR_MS);\n\t\t\tif (n == 1')
sub(s, '\tbool clear = false;\n\t*transferable', '\tvm_size_t clearedBytes = 0;\n\t*transferable')
sub(s, '\t\t\t\t\tclear = slot.clear;', '\t\t\t\t\tclearedBytes = slot.clearedBytes;')
sub(s, 'if (memory != NULL && !clear) {\n\t\t\tbzero(memory->getBytesNoCopy(), bytes);', 'if (memory != NULL && clearedBytes < bytes) {\n\t\t\tbzero(static_cast<uint8_t *>(memory->getBytesNoCopy()) + clearedBytes, bytes - clearedBytes);')
dest=Path('candidate/iokit/Kernel')
dest.mkdir(parents=True,exist_ok=True)
patch=''
for f in files:
 (dest/f).write_text(b[f])
 patch+=''.join(unified_diff(a[f].splitlines(True),b[f].splitlines(True),'a/iokit/Kernel/'+f,'b/iokit/Kernel/'+f))
Path('0001-yield-surface-reclaim-to-pending-swaps.patch').write_text(patch)
