from pathlib import Path
import json
import subprocess
import sys
stage = Path(sys.argv[1])
base = stage.parent / 'v160-submit-cellular/build-tree'
path = base / '.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp'
original = path.read_text()
s=original
def replace(old,new):
    global s
    assert s.count(old)==1,repr(old)
    s=s.replace(old,new)

replace('static void\nthorDpuScratchTrial(', 'static bool\nthorDpuScratchTrial(')
a=s.index("static bool\nthorDpuScratchTrial")
b=s.index("static void\nthorDpuProbe",a)
section=s[a:b].replace(' return;',' return false;').replace('\n\t\treturn;','\n\t\treturn false;')
section=section.replace('thorDpuMarker("THOR DPU SCRATCH: PASS new-address latch and original-address restore\\n");', 'thorDpuMarker("THOR DPU SCRATCH: PASS new-address latch and original-address restore\\n");\n\t\treturn true;')
section=section.replace('new scanout unqualified\\n");\n\t}\n}', 'new scanout unqualified\\n");\n\t}\n\treturn false;\n}')
assert 'return;' not in section
s=s[:a]+section+s[b:]
support='''/* Opt-in A/B test only. Two observed scans are the existing conservative
 * retirement qualification; while they are pending neither buffer is writable.
 * Preserve both mappings if ownership can no longer be determined. */
struct ThorDpuLiveFlip {
	ThorDpuMappings read = {};
	ThorDpuFlipMaps write = {};
	ThorDpuScratch buffer = {};
	uint32_t front = 0, original = 0, scratch = 0;
	unsigned frames = 0;
	uint64_t powerEpoch = 0;
	bool enabled = false, uncertain = false;

	bool restore()
	{
		if (!enabled && !uncertain) return true;
		enabled = false;
		if (front == original && !uncertain) {
			uint32_t pending = 0;
			if (thorDpuScratchRoute(read, original, pending) && !pending) return true;
			uncertain = true;
		}

		/* A timeout can leave either address selected. Only start a fresh
		 * transaction once both pipes agree and CTL has no pending work. */
		uint32_t pending = 0;
		const uint32_t candidates[] = { original, scratch };
		for (const auto candidate : candidates) {
			if (!thorDpuScratchRoute(read, candidate, pending) || pending) continue;
			if (thorDpuScratchSubmit(read, write, candidate, original, "live-restore") == ThorDpuScratchLatched) {
				front = original;
				uncertain = false;
				return true;
			}
			break;
		}
		uncertain = true;
		return false;
	}
};

static bool
thorDpuLiveRequested()
{
	auto *chosen = IORegistryEntry::fromPath("/chosen", gIODTPlane);
	if (!chosen) return false;
	const auto *data = OSDynamicCast(OSData, chosen->getProperty("thor-live-double-buffer"));
	uint32_t requested = 0;
	if (data && data->getLength() == sizeof(requested)) {
		memcpy(&requested, data->getBytesNoCopy(), sizeof(requested));
	}
	chosen->release();
	return requested == 1;
}

static void
thorDpuLiveEnable(ThorDpuLiveFlip &live, IOLock *lock, uint64_t framebuffer)
{
	const uint64_t physical = thorDpuReservedScratch();
	if (!physical) return;
	live.read.gcc = io_map(kThorGccDispAhb & ~0xffful, 0x1000, VM_WIMG_IO, VM_PROT_READ, true);
	live.read.clocks = io_map(kThorDispCc + 0x8000, 0x2000, VM_WIMG_IO, VM_PROT_READ, true);
	live.read.mdss = io_map(kThorMdss, 0x84000, VM_WIMG_IO, VM_PROT_READ, true);
	live.write.ctl = io_map(kThorMdss + 0x16000, 0x1000, VM_WIMG_IO, VM_PROT_READ | VM_PROT_WRITE, true);
	for (unsigned i = 0; i < 2; ++i) {
		live.write.pipes[i] = io_map(kThorMdss + kThorSsppOffset[i], 0x1000,
		    VM_WIMG_IO, VM_PROT_READ | VM_PROT_WRITE, true);
	}
	live.buffer.memory = IOMemoryDescriptor::withPhysicalAddress(physical, kThorScratchBytes, kIODirectionInOut);
	if (live.buffer.memory) {
		live.buffer.mapping = live.buffer.memory->createMappingInTask(kernel_task, 0,
		    kIOMapAnywhere | kIOMapCopybackCache);
	}
	if (!live.read.gcc || !live.read.clocks || !live.read.mdss || !live.write.ctl ||
	    !live.write.pipes[0] || !live.write.pipes[1] || !live.buffer.mapping ||
	    live.buffer.mapping->getLength() != kThorScratchBytes || !live.buffer.mapping->getAddress()) return;

	IOLockLock(lock);
	/* The verified probe restored the physical boot framebuffer already. */
	if (thorDpuRefreshRouteMatches(live.read, framebuffer) &&
	    thorDsiDomainAudit(live.read, kThorDsi[0])) {
		live.original = live.front = static_cast<uint32_t>(framebuffer);
		live.scratch = static_cast<uint32_t>(physical);
		live.enabled = true;
		thorDpuMarker("THOR LIVE FLIP: enabled for 24 eligible complete frames (two-scan guard)\\n");
	}
	IOLockUnlock(lock);
}

'''
replace('static void\nthorDpuProbe(uint64_t framebuffer, const uint8_t *source, IOLock *lock)\n',
support+'static void\nthorDpuProbe(uint64_t framebuffer, const uint8_t *source, IOLock *lock, ThorDpuLiveFlip &live)\n')
replace('\tif (trial && panel120 && source) thorDpuScratchTrial(map, framebuffer, source, lock);',
'''	if (trial && panel120 && source && thorDpuScratchTrial(map, framebuffer, source, lock) &&
	    thorDpuLiveRequested()) {
		thorDpuLiveEnable(live, lock, framebuffer);
	}''')
replace('\tbool            fThorDpuProbePending;', '\tbool            fThorDpuProbePending;\n\tThorDpuLiveFlip  fThorLiveFlip;')
replace('void drawLayer(MiniIOSurface * s, const int32_t * src, const int32_t * dst);',
        'void drawLayer(MiniIOSurface * s, const int32_t * src, const int32_t * dst, uint8_t *panel = nullptr);')
replace('struct RowJob {\n\tconst uint8_t * pixels;',
        'struct RowJob {\n\tconst uint8_t * pixels;\n\tuint8_t *       panel;')
a=s.index('void\nIOMobileFramebuffer::drawRows')
b=s.index('static constexpr int32_t kHelperRowGrain',a)
s=s[:a]+s[a:b].replace('fBase','job->panel')+s[b:]
replace('IOMobileFramebuffer::drawLayer(MiniIOSurface * s, const int32_t * src, const int32_t * dst)',
        'IOMobileFramebuffer::drawLayer(MiniIOSurface * s, const int32_t * src, const int32_t * dst, uint8_t *panel)')
replace('\tjob.pixels = s->pixels();',
        '\tjob.pixels = s->pixels();\n\tjob.panel = panel ? panel : fBase;')
replace('thorDpuProbe(vinfo.v_physaddr, source, fb->fLock);',
        'thorDpuProbe(vinfo.v_physaddr, source, fb->fLock, fb->fThorLiveFlip);')
replace('IOMobileFramebuffer::clearPanel(void)\n{\n',
'''IOMobileFramebuffer::clearPanel(void)
{
#if XNU_PONG_ADRENO_PLATFORM
	if ((fThorLiveFlip.enabled || fThorLiveFlip.uncertain) && !fThorLiveFlip.restore()) return;
#endif
''')
replace('\tfor (unsigned layer = 0; layer < SWAP_LAYERS; layer++) {\n\t\tuint32_t sid = swapWord(swap, SWAP_SURFACE(layer));\n\t\tint32_t src[4], dst[4];',
'''	uint8_t *flipTarget = nullptr;
#if XNU_PONG_ADRENO_PLATFORM
	uint32_t nextScanout = 0;
	auto &live = fThorLiveFlip;
	if (live.enabled || live.uncertain) {
		if (live.frames == 0) live.powerEpoch = powerEpoch;
		uint32_t pending = 0;
		const bool eligible = live.enabled && !live.uncertain && live.frames < 24 &&
		    powerEpoch == live.powerEpoch && desktop && fThorNativeCpuCopy && fGraphics && base &&
		    !swapWord(swap, SWAP_SURFACE(1)) && !swapWord(swap, SWAP_SURFACE(2)) &&
		    !swapWord(swap, SWAP_SURFACE(3)) && canDrawLinearBGRA(base) && !fDiff &&
		    base->info.width == 1440 && base->info.height == 3200 &&
		    !source[0] && !source[1] && source[2] == 1440 && source[3] == 3200 &&
		    !destination[0] && !destination[1] && destination[2] == 1440 && destination[3] == 3200;
		if (eligible && thorDpuScratchRoute(live.read, live.front, pending) && !pending) {
			nextScanout = live.front == live.original ? live.scratch : live.original;
			flipTarget = nextScanout == live.original ? fBase :
			    reinterpret_cast<uint8_t *>(live.buffer.mapping->getAddress());
		} else if (!live.restore()) {
			IOLockUnlock(fLock);
			return kIOReturnNotReady;
		}
	}
#endif
	for (unsigned layer = 0; layer < SWAP_LAYERS; layer++) {
		uint32_t sid = swapWord(swap, SWAP_SURFACE(layer));
		int32_t src[4], dst[4];''')
replace('if (!gpuFrame) drawLayer(s, src, dst);','if (!gpuFrame) drawLayer(s, src, dst, flipTarget);')
replace('''#if XNU_PONG_ADRENO_PLATFORM
	if (layers != 0) {
		fGpuClearDeferred = false;''',
'''#if XNU_PONG_ADRENO_PLATFORM
	if (flipTarget) {
		if (nextScanout == live.scratch) {
			constexpr unsigned chunk = 64 * 1024;
			for (IOByteCount offset = 0; offset < kThorScratchBytes; offset += chunk) {
				const IOByteCount left = kThorScratchBytes - offset;
				flush_dcache64(reinterpret_cast<vm_offset_t>(flipTarget) + offset,
				    static_cast<unsigned>(left < chunk ? left : chunk), 0);
			}
		}
		if (powerEpoch != __atomic_load_n(&fPowerRequestEpoch, __ATOMIC_ACQUIRE)) {
			(void)live.restore();
			IOLockUnlock(fLock);
			return kIOReturnNotReady;
		}
		const auto result = thorDpuScratchSubmit(live.read, live.write, live.front, nextScanout, "live");
		if (result != ThorDpuScratchLatched) {
			live.uncertain = true;
			(void)live.restore();
			IOLockUnlock(fLock);
			return kIOReturnNotReady;
		}
		live.front = nextScanout;
		++live.frames;
	}
	if (layers != 0) {
		fGpuClearDeferred = false;''')
target = stage / 'MiniIOMobileFramebuffer.cpp'
target.write_text(s)
import difflib
path_str = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
(stage/'thor-live-flip-experiment.patch').write_text(''.join(difflib.unified_diff(
    original.splitlines(keepends=True), s.splitlines(keepends=True), 'a/'+path_str,'b/'+path_str)))
meta_dir = base / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT'
report = json.JSONDecoder().raw_decode((meta_dir/'MiniIOMobileFramebuffer.cpo.json').read_text().strip())[0]
args = report['arguments']
args.extend(('-I', str(path.parent)))
args[args.index(str(path))] = str(target)
args[args.index('-o')+1] = str(stage / 'MiniIOMobileFramebuffer.cpo')
for key in ('-MF','-MJ','-MT'):
    if key in args:
        args[args.index(key)+1]=str(stage / ('compile-experiment'+key.replace('-','.')))
with (stage/'compile.log').open('w') as log:
    subprocess.run(args, cwd=report['directory'], stdout=log, stderr=subprocess.STDOUT, check=True)
