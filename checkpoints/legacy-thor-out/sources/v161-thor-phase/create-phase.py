from pathlib import Path
import difflib
import json
import subprocess

stage = Path.cwd()
base = stage.parent / 'v160-submit-cellular/build-tree'
path = base / '.cache/xnu-work/iokit/Kernel/MiniIOMobileFramebuffer.cpp'
original = path.read_text()
source = original

def replace(old, new):
    global source
    assert source.count(old) == 1, old
    source = source.replace(old, new)

replace('thorDpuClocksReady(const ThorDpuMappings &map)\n',
        'thorDpuClocksReady(const ThorDpuMappings &map, bool report = true)\n')
replace('\t\tIOLog("THOR DPU PROBE: skip GCC DISP AHB cbcr=%#x\\n", gcc);',
        '\t\tif (report) IOLog("THOR DPU PROBE: skip GCC DISP AHB cbcr=%#x\\n", gcc);')
replace('\t\tIOLog("THOR DPU PROBE: skip DISPCC gdsc=%#x ahb=%#x mdp=%#x\\n", gdsc, ahb, mdp);',
        '\t\tif (report) IOLog("THOR DPU PROBE: skip DISPCC gdsc=%#x ahb=%#x mdp=%#x\\n", gdsc, ahb, mdp);')
replace('thorDpuRefreshRouteMatches(const ThorDpuMappings &map, uint64_t framebuffer)\n{\n\tif (framebuffer != 0xb8000000 || !thorDpuClocksReady(map)) return false;',
        'thorDpuRefreshRouteMatches(const ThorDpuMappings &map, uint64_t framebuffer, bool report = true)\n{\n\tif (framebuffer != 0xb8000000 || !thorDpuClocksReady(map, report)) return false;')
replace('\t\tthorDpuMarker("THOR DPU REFRESH: skip unexpected CTL0 or INTF1 route\\n");',
        '\t\tif (report) thorDpuMarker("THOR DPU REFRESH: skip unexpected CTL0 or INTF1 route\\n");')
replace('\t\t\tthorDpuMarker("THOR DPU REFRESH: skip unexpected VIG0/VIG1 framebuffer\\n");',
        '\t\t\tif (report) thorDpuMarker("THOR DPU REFRESH: skip unexpected VIG0/VIG1 framebuffer\\n");')
replace('''/* Sample hardware during real interaction as well as at startup. The worker
 * sleeps outside the presenter and reads only the already-qualified route. */
static void
thorDpuInteractionAudit(const ThorDpuMappings &map, uint64_t framebuffer)''', r'''struct ThorDpuPhaseAudit {
	/* The probe owns the mappings. It publishes them to the presenter only
	 * while the existing interaction window is armed, under fLock. */
	static constexpr unsigned Limit = 12;
	struct Phase {
		uint32_t frame, read, writeLine;
	};
	struct Sample {
		uint64_t start, finish;
		uint32_t swap;
		Phase before, after;
	};
	const ThorDpuMappings *map;
	uint64_t framebuffer, next;
	unsigned count, missed;
	Sample samples[Limit];

	bool readPhase(Phase &phase) const {
		if (!thorDpuRefreshRouteMatches(*map, framebuffer, false)) return false;
		const vm_offset_t intf = map->mdss + kThorIntfOffset[0];
		if (thorDpuRead(intf + kThorIntfAutorefresh) != kThorRefreshEachTe) return false;
		/* The TE read pointer packs frame and line into one word. The
		 * write pointer is separate. Keep both when the outer frame agrees. */
		phase.frame = thorDpuRead(intf + kThorIntfFrameCount);
		phase.read = thorDpuRead(intf + 0x298);
		phase.writeLine = thorDpuRead(intf + 0x2b0) & 0xffff;
		return phase.frame == thorDpuRead(intf + kThorIntfFrameCount);
	}

	bool begin(uint32_t swap) {
		if (!map || count + missed >= Limit || mach_absolute_time() < next) return false;
		clock_interval_to_deadline(40, kMillisecondScale, &next);
		Sample &sample = samples[count];
		if (!readPhase(sample.before)) {
			++missed;
			return false;
		}
		sample.swap = swap;
		sample.start = mach_absolute_time();
		return true;
	}

	void end(bool samePower) {
		Sample &sample = samples[count];
		sample.finish = mach_absolute_time();
		if (samePower && readPhase(sample.after)) ++count;
		else ++missed;
	}

	void report(unsigned window) const {
		for (unsigned i = 0; i < count; ++i) {
			const Sample &sample = samples[i];
			uint64_t startNs, copyNs;
			absolutetime_to_nanoseconds(sample.start, &startNs);
			absolutetime_to_nanoseconds(sample.finish - sample.start, &copyNs);
			IOLog("THOR DPU PHASE: window=%u swap=%u start_us=%llu copy_us=%llu "
			    "intf=%u/%u te_frame=%u/%u te_line=%u/%u write_line=%u/%u\n",
			    window, sample.swap, startNs / 1000, copyNs / 1000,
			    sample.before.frame, sample.after.frame,
			    sample.before.read >> 16, sample.after.read >> 16,
			    sample.before.read & 0xffff, sample.after.read & 0xffff,
			    sample.before.writeLine, sample.after.writeLine);
		}
		IOLog("THOR DPU PHASE: window=%u samples=%u rejected=%u\n", window, count, missed);
	}
};

/* Sample hardware during real interaction as well as at startup. The worker
 * sleeps outside the presenter and reads only the already-qualified route. */
static void
thorDpuInteractionAudit(const ThorDpuMappings &map, uint64_t framebuffer,
    IOLock *lock, ThorDpuPhaseAudit *phase)''')
replace('''		const uint64_t start = mach_absolute_time();
		IOSleep(750);
		if (!thorDpuRefreshRouteMatches(map, framebuffer))''','''		const uint64_t start = mach_absolute_time();
		const bool measurePhase = phase && configStart == kThorRefreshEachTe;
		if (measurePhase) {
			IOLockLock(lock);
			phase->framebuffer = framebuffer;
			phase->count = phase->missed = 0;
			phase->next = 0;
			phase->map = &map;
			IOLockUnlock(lock);
		}
		IOSleep(750);
		if (measurePhase) {
			IOLockLock(lock);
			phase->map = nullptr;
			IOLockUnlock(lock);
		}
		if (!thorDpuRefreshRouteMatches(map, framebuffer))''')
replace('''		    countEnd, countEnd - countStart, enqueueDelta, writebackDelta, configStart, configEnd);
	}
}''','''		    countEnd, countEnd - countStart, enqueueDelta, writebackDelta, configStart, configEnd);
		if (measurePhase) phase->report(samples);
	}
}''')
replace('thorDpuProbe(uint64_t framebuffer, const uint8_t *source, IOLock *lock)\n',
        'thorDpuProbe(uint64_t framebuffer, const uint8_t *source, IOLock *lock, ThorDpuPhaseAudit *phase)\n')
replace('\tthorDpuInteractionAudit(map, framebuffer);',
        '\tthorDpuInteractionAudit(map, framebuffer, lock, panel120 && source ? phase : nullptr);')
replace('\tbool            fThorDpuProbePending;',
        '\tbool            fThorDpuProbePending;\n\tThorDpuPhaseAudit fThorDpuPhase = {};')
replace('\tthorDpuProbe(vinfo.v_physaddr, source, fb->fLock);',
        '\tthorDpuProbe(vinfo.v_physaddr, source, fb->fLock, &fb->fThorDpuPhase);')
replace('''			if (!gpuFrame) drawLayer(s, src, dst);''','''			if (!gpuFrame) {
#if XNU_PONG_ADRENO_PLATFORM
				const bool measurePhase = fThorDpuPhase.map && desktop && layer == 0 &&
				    fGraphics && !fDiff && !swapWord(swap, SWAP_SURFACE(1)) &&
				    !swapWord(swap, SWAP_SURFACE(2)) && !swapWord(swap, SWAP_SURFACE(3)) &&
				    canDrawLinearBGRA(s) && s->info.width >= fPanelWidth &&
				    s->info.height >= fPanelHeight &&
				    !src[0] && !src[1] && !dst[0] && !dst[1] &&
				    src[2] == static_cast<int32_t>(fPanelWidth) &&
				    src[3] == static_cast<int32_t>(fPanelHeight) &&
				    dst[2] == src[2] && dst[3] == src[3] && fThorDpuPhase.begin(swapID);
#endif
				drawLayer(s, src, dst);
#if XNU_PONG_ADRENO_PLATFORM
				if (measurePhase) {
					fThorDpuPhase.end(powerEpoch ==
					    __atomic_load_n(&fPowerRequestEpoch, __ATOMIC_ACQUIRE));
				}
#endif
			}''')

target = stage / 'MiniIOMobileFramebuffer.cpp'
target.write_text(source)
rel = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
(stage / 'thor-dpu-readonly-phase.patch').write_text(''.join(difflib.unified_diff(
    original.splitlines(keepends=True), source.splitlines(keepends=True), 'a/' + rel, 'b/' + rel)))
metadata = base / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json'
report = json.JSONDecoder().raw_decode(metadata.read_text().strip())[0]
args = report['arguments']
args.extend(('-I', str(path.parent)))
args[args.index(str(path))] = str(target)
args[args.index('-o') + 1] = str(stage / 'MiniIOMobileFramebuffer.cpo')
for flag in ('-MF', '-MJ', '-MT'):
    if flag in args:
        args[args.index(flag) + 1] = str(stage / ('compile-phase' + flag.replace('-', '.')))
with (stage / 'compile.log').open('w') as log:
    result = subprocess.run(args, cwd=report['directory'], stdout=log, stderr=subprocess.STDOUT)
raise SystemExit(result.returncode)
