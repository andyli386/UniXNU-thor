from pathlib import Path
import difflib
import json
import subprocess

stage = Path(__file__).resolve().parent
tree = stage.parent / 'v163-fence-pas' / 'build-tree'
worktree = tree / '.cache/xnu-work'
relative = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
baseline = worktree / relative
before = baseline.read_text()
after = before

def edit(old, new):
    global after
    if after.count(old) != 1:
        raise RuntimeError(f'Source mismatch at {old[:90]!r}')
    after = after.replace(old, new)

capture = '''	fLastWriteback = drawn;
	if (fThorRetainedCadence && desktop && surfaces[0]) {
		__atomic_fetch_add(&gThorFrameWritebacks, 1, __ATOMIC_RELAXED);
		thorSwitcherCapture(swapID, baseSurface, enqueued, dequeued, ready, shown, drawn, readTiming, gpuFrame);
	}
'''
edit(capture, '')
sample_start = '''	uint64_t frameFingerprint = 0, sampleUs = 0;
	unsigned nearWhite = 0, nearBlack = 0, samples = 0;
	if (exactNativeSample) {
'''
sample_end = '''		sampleUs = micros(mach_absolute_time() - sampleBegan);
	}
'''
i = after.index(sample_start)
j = after.index(sample_end, i) + len(sample_end)
sample_body = after[i + len(sample_start):j - len(sample_end)]
edit(after[i:j] + '''	readers.release();
''', '''	if (!releaseNativeReadersEarly) {
		sampleNativeSource();
		readers.release();
	}
	if (releaseNativeReadersEarly && cadenceReceipt) {
		static unsigned earlyReaderReceipts;
		if (__atomic_load_n(&earlyReaderReceipts, __ATOMIC_RELAXED) < 8 &&
		    __atomic_fetch_add(&earlyReaderReceipts, 1, __ATOMIC_RELAXED) < 8) {
			IOLog("PONG DISPLAY V164: swap=%u done_us=%llu reader_released_us=%llu "
			    "post_copy_us=%llu sample_us=%llu\\n", swapID, micros(drawn),
			    micros(earlyReaderReleased), micros(earlyReaderReleased - drawn), sampleUs);
		}
	}
''')
edit('''	// The display reader keeps this source stable until show() returns.
''', '''	// Compute an optional fingerprint under the display-reader hold.
''')
edit('''	const uint32_t sampleWidth = fPanelWidth, sampleHeight = fPanelHeight;
#endif''', '''	const uint32_t sampleWidth = fPanelWidth, sampleHeight = fPanelHeight;
	uint64_t frameFingerprint = 0, sampleUs = 0;
	unsigned nearWhite = 0, nearBlack = 0, samples = 0;
	const auto sampleNativeSource = [&] {
		if (!exactNativeSample) return;
''' + sample_body + '''		sampleUs = micros(mach_absolute_time() - sampleBegan);
	};

	// CPU drawing is synchronous, including all row workers. The Thor panel
	// reads fBase, so the source displayReaders can end at the last CPU
	// read, before trace, accounting and log work. Queued swap references
	// still keep the IOSurfaces alive until presenter retirement.
	const bool releaseNativeReadersEarly = desktop && fThorNativeCpuCopy && !gpuFrame;
	uint64_t earlyReaderReleased = 0;
	if (releaseNativeReadersEarly) {
		sampleNativeSource();
		readers.release();
		if (cadenceReceipt) earlyReaderReleased = mach_absolute_time();
	}
''' + capture + '''#endif''')

target = stage / baseline.name
target.write_text(after)
patch = stage / 'thor-v164-display-reader-release.patch'
patch.write_text(''.join(difflib.unified_diff(before.splitlines(keepends=True),
    after.splitlines(keepends=True), 'a/' + relative, 'b/' + relative)))
subprocess.run(['/usr/bin/git', 'apply', '--check', '--whitespace=error', str(patch)],
    cwd=worktree, check=True)

metadata = tree / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json'
report = json.JSONDecoder().raw_decode(metadata.read_text().strip())[0]
args = report['arguments']
args.extend(('-I', str(baseline.parent)))
args[args.index(str(baseline))] = str(target)
args[args.index('-o') + 1] = str(stage / 'MiniIOMobileFramebuffer.cpo')
for flag in ('-MF', '-MJ', '-MT'):
    if flag in args:
        args[args.index(flag) + 1] = str(stage / ('compile-early-display-reader' + flag.replace('-', '.')))
with (stage / 'compile.log').open('w') as log:
    result = subprocess.run(args, cwd=report['directory'], stdout=log, stderr=subprocess.STDOUT)
raise SystemExit(result.returncode)
