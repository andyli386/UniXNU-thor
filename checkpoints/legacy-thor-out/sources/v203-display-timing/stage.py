import difflib, hashlib, json, subprocess
from pathlib import Path
out = Path(__file__).resolve().parent
tree = out.parent / 'v202-swipe-recovery/build-tree'
rel = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
base = tree / '.cache/xnu-work' / rel
old = base.read_text()
assert hashlib.sha256(old.encode()).hexdigest() == '876770b1a8bfa23ded374afeccdd46751ab26ff5fbd5fe1faa08f4e56e5a137d'
new = old
def replace(a,b):
    global new
    assert new.count(a) == 1, a
    new = new.replace(a,b)
replace('\tbool            fThorObserveFrames;',
        '\tbool            fThorSoftware120Cadence;\n\tuint32_t        fSoftwareBeatsAlreadyDue;\n\tbool            fThorObserveFrames;')
a='\tfThorNativeCpuCopy = nativeThorWorkspace && !fGpuOnly && gThorNativeGpuCopy == 0;'
replace(a, a+'''
	uint32_t softwareUI = 0;
	fThorSoftware120Cadence = fThorNativeCpuCopy && fRefreshHz == 120 &&
	    PE_parse_boot_argn("pong_ui_software", &softwareUI, sizeof(softwareUI)) && softwareUI == 1;
	fSoftwareBeatsAlreadyDue = 0;''')
replace('''		if (fBeat == 0 || began - next > period * 3 / 2) {
			fBeat = began;
		} else {''','''		if (fBeat == 0 || began - next > period * 3 / 2) {
			fBeat = began;
#if XNU_PONG_ADRENO_PLATFORM
		} else if (fThorSoftware120Cadence && desktop && surfaces[0] &&
		    began >= fBeat && began - fBeat >= period) {
			/* The ready frame has reached its software deadline. Reanchor to
			 * this presentation so a missed tick cannot delay it another period. */
			fBeat = began;
			++fSoftwareBeatsAlreadyDue;
#endif
		} else {''')
a='\t\tif (fStatTouchFrameGaps) {'
replace(a,'''		if (fSoftwareBeatsAlreadyDue) {
			IOLog("THOR SOFTWARE PACE: ready at or after deadline=%u\\n", fSoftwareBeatsAlreadyDue);
			fSoftwareBeatsAlreadyDue = 0;
		}
'''+a)
source = out/'MiniIOMobileFramebuffer.cpp'
source.write_text(new)
patch = out/'0001-honor-due-software-present.patch'
patch.write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True), 'a/'+rel, 'b/'+rel)))
print('patch',hashlib.sha256(patch.read_bytes()).hexdigest(),flush=True)
rec = next((tree/'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT').glob('MiniIOMobileFramebuffer.cpo.json'))
db = json.loads(rec.read_text().strip().rstrip(','))
args = list(db['arguments'])
args[1:1] = ['-iquote',str(base.parent)]
args[args.index(db['file'])] = str(source)
args[args.index('-o')+1] = str(out/'MiniIOMobileFramebuffer.o')
for flag in ['-MF','-MJ','-MT','-MMD','-MD']:
    if flag in args:
        i = args.index(flag)
        del args[i:i + (2 if flag in ('-MF','-MJ','-MT') else 1)]
with (out/'clang.log').open('w') as log:
    subprocess.run(args,cwd=db['directory'],stdout=log,stderr=subprocess.STDOUT,check=True)
print(subprocess.check_output(['file',str(out/'MiniIOMobileFramebuffer.o')],text=True),end='')
