import hashlib
import json
import pathlib
import subprocess

base = pathlib.Path('/__THOR_ARCHIVE__/THOR_OUT/v174-cellular/build-tree/.cache/xnu-work')
relative = 'iokit/Kernel/MiniIOSurface.cpp'
source = (base / relative).read_text()
worked = source

def replace(old, new):
    global worked
    assert worked.count(old) == 1, old
    worked = worked.replace(old, new)

replace('void abandonGpuHolds(void);', 'unsigned poisonGpuHolds(void);\n\tvoid closeSurfaces(void);')
replace('\tstruct minisurf_client_ref *    fRefs;', '\tbool                            fClosing = false;\n\tstruct minisurf_client_ref *    fRefs;')
replace('\tvoid dropRef(struct minisurf_client_ref * ref);', '\tstruct minisurf_client_ref takeRef(struct minisurf_client_ref * ref);\n\tvoid dropRef(struct minisurf_client_ref * ref);')
replace('IOSurfaceRootUserClient::clientClose(void)\n{\n\tIOLockLock(gSurfaceLock);\n\tabandonGpuHolds();\n\twhile (fRefCount != 0) {\n\t\tdropRef(&fRefs[fRefCount - 1]);\n\t}\n\tIOLockUnlock(gSurfaceLock);',
    'IOSurfaceRootUserClient::clientClose(void)\n{\n\tcloseSurfaces();')
start = worked.index('void\nIOSurfaceRootUserClient::free(void)')
end = worked.index('\n/* All three with the lock held. */', start)
replace(worked[start:end], '''/* Both the last client reference and any GPU hold keep the surface alive
 * until their mappings and writer records have been detached. */
static void
removeRefUsage(const struct minisurf_client_ref &ref)
{
	auto *surface = ref.surface;
	for (unsigned c = 0; c < 2; c++) {
		surface->useCount[c] -= ref.use[c];
	}
	surface->shared()->useCount = (uint64_t) surface->useCount[1] << 32 | surface->useCount[0];
}

/* With gSurfaceLock held, retire the logical holder immediately. Retain a
 * surviving surface so its wrapped-client backing cannot complete before
 * the detached client's own maps have been released. */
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
		IOLog("PONG IOSURFACE V175 CLOSE: phase=begin caller_pid=%d refs=%u gpu_holds=%u\\n",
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
		IOLog("PONG IOSURFACE V175 CLOSE: phase=end caller_pid=%d refs=%u gpu_holds=%u elapsed_us=%llu\\n",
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
''')
replace('IOMemoryMap * map, *pixelMap = NULL;\n\n\tif (fRefCount == fRefCapacity)',
        'IOMemoryMap * map, *pixelMap = NULL;\n\n\tif (fClosing) {\n\t\treturn NULL;\n\t}\n\tif (fRefCount == fRefCapacity)')
start = worked.index('void\nIOSurfaceRootUserClient::dropRef(')
end = worked.index('\nstatic uint32_t', start)
replace(worked[start:end], '''struct minisurf_client_ref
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
''')
start = worked.index('void IOSurfaceRootUserClient::abandonGpuHolds(void)')
end = worked.index('IOReturn IOSurfaceRootUserClient::gpuHandoff', start)
replace(worked[start:end], '''/* With gSurfaceLock held, keep only references to retired surfaces for
 * closeSurfaces() to release outside the lock. */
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
''')
replace('IOLockLock(gSurfaceLock);\n    if(args->scalarInput[1]==0) {', '''IOLockLock(gSurfaceLock);
    if (fClosing) {
        IOLockUnlock(gSurfaceLock);
        object->release();
        return kIOReturnNotReady;
    }
    if(args->scalarInput[1]==0) {''')
replace('''	if (ref != NULL) {
		dropRef(ref);
	}
	IOLockUnlock(gSurfaceLock);
	return ref ? kIOReturnSuccess : kIOReturnNotFound;''', '''	struct minisurf_client_ref detached = {};
	if (ref != NULL) {
		detached = takeRef(ref);
		detachRefHolder(detached);
	}
	IOLockUnlock(gSurfaceLock);
	if (detached.surface == NULL) {
		return kIOReturnNotFound;
	}
	releaseDetachedRef(detached);
	return kIOReturnSuccess;''')

pathlib.Path('baseline.cpp').write_text(source)
pathlib.Path('patched.cpp').write_text(worked)
diff = subprocess.run(['diff', '-u', '-L', f'a/{relative}', '-L', f'b/{relative}', 'baseline.cpp', 'patched.cpp'], capture_output=True)
assert diff.returncode == 1
patch_path = pathlib.Path('0002-iosurface-detach-client-mappings-before-unlocked-release.patch')
patch_path.write_bytes(diff.stdout)
sha256 = lambda data: hashlib.sha256(data).hexdigest()
pathlib.Path('source-sha256.json').write_text(json.dumps({
    'patch': sha256(diff.stdout), 'files': {relative: {
        'before': sha256(source.encode()), 'after': sha256(worked.encode()),
    }},
}, indent=2) + '\n')
subprocess.run(['git', '-C', str(base), 'apply', '--check', '--whitespace=error', str(patch_path.resolve())], check=True)
