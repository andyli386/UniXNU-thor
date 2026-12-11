from pathlib import Path
import hashlib, difflib, subprocess, json
out=Path(__file__).resolve().parent
tree=out.parent/'v205-software-display/build-tree'
rel='iokit/Kernel/MiniIOMobileFramebuffer.cpp'
base=tree/'.cache/xnu-work'/rel
old=base.read_text()
assert hashlib.sha256(old.encode()).hexdigest()=='264e2f3cbecf0c5c2d6b786606b0a5105b46ef7f9433e90ee90346f81dce426e'
new=old
def change(a,b):
    global new
    assert new.count(a)==1, a
    new=new.replace(a,b)
change('\tuint32_t        fSoftwareBeatsAlreadyDue;', '''	bool            fThorInteractivePresent;
	uint32_t        fInteractiveReadyFrames;
	uint32_t        fSoftwareBeatsAlreadyDue;''')
anchor='\tfSoftwareBeatsAlreadyDue = 0;\n\tfReportedRetainedCadence = false;'
change(anchor,'''	fThorInteractivePresent = fThorSoftware120Cadence &&
	    !PE_parse_boot_argn("fb_beat", &beatOverride, sizeof(beatOverride));
	fInteractiveReadyFrames = 0;
'''+anchor)
a='''	}
#endif
	if (pace) {
		uint64_t period, aim, next;'''
change(a,'''	} else if (pace && fThorInteractivePresent && desktop && surfaces[0]) {
		const uint64_t touch = pong_touch_last_event_time();
		/* CoreAnimation has supplied a ready frame during input. The independent
		 * software beat has no panel phase and holds its IOSurface readers.
		 * Resume ordinary pacing from a fresh anchor when interaction ends. */
		if (touch && touch <= ready && micros(ready - touch) <= 90000) {
			pace = false;
			fBeat = fReady = 0;
			++fInteractiveReadyFrames;
		}
	}
#endif
	if (pace) {
		uint64_t period, aim, next;''')
a='''		if (fSoftwareBeatsAlreadyDue) {'''
change(a,'''		if (fInteractiveReadyFrames) {
			IOLog("THOR PRESENT V206: recent-input frames on readiness=%u\\n", fInteractiveReadyFrames);
			fInteractiveReadyFrames = 0;
		}
'''+a)
src=out/'MiniIOMobileFramebuffer.cpp'
src.write_text(new)
patch=out/'0001-present-ready-software-frames-during-input.patch'
patch.write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+rel,'b/'+rel)))
print('src',hashlib.sha256(src.read_bytes()).hexdigest(),'patch',hashlib.sha256(patch.read_bytes()).hexdigest(),flush=True)
rec=tree/'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json'
db=json.loads(rec.read_text().strip().rstrip(','))
args=list(db['arguments'])
args[1:1]=['-iquote',str(base.parent)]
args[args.index(db['file'])]=str(src)
args[args.index('-o')+1]=str(out/'MiniIOMobileFramebuffer.o')
for flag in ['-MF','-MJ','-MT','-MMD','-MD']:
    if flag in args:
        i=args.index(flag);del args[i:i+(2 if flag in ('-MF','-MJ','-MT') else 1)]
with (out/'compile.log').open('w') as log:
    subprocess.run(args,cwd=db['directory'],stdout=log,stderr=subprocess.STDOUT,check=True)
print(subprocess.check_output(['file',str(out/'MiniIOMobileFramebuffer.o')],text=True))
