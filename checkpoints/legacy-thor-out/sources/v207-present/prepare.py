from pathlib import Path
import difflib,hashlib,subprocess,json
out=Path(__file__).resolve().parent
tree=out.parent/'v206-optimized/build-tree'
rep={'iokit/Kernel/MiniIOMobileFramebuffer.cpp':'e2827b0870fc26c5c6bc60eddc51bf5aeeba01e59106b42a0760242b35c71e79','osfmk/kern/task_policy.c':'ee8536dc49addf51d526d94b0bd6aa9c11c444b0974ad4e77b1e6ee79727f19e'}
patch=''
for rel,sha in rep.items():
    base=tree/'.cache/xnu-work'/rel
    old=base.read_text()
    assert hashlib.sha256(old.encode()).hexdigest()==sha
    s=old
    def sub(a,b):
        global s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    if rel.endswith('.cpp'):
        a='struct ThorFrameReceipt {'
        sub(a,(out/'photo.inc').read_text()+'\n'+a)
        a='\tThorFrameReceiptQueue *fThorFrameReceiptQueue;'
        sub(a,a+'\n\tThorPhotosSampleBudget fThorPhotosSamples;')
        a='''	if(fGpuOnly && !gpuFrame) {'''
        start='''#if XNU_PONG_ADRENO_PLATFORM
	const uint64_t photosRole = __atomic_load_n(&gThorPhotosRole, __ATOMIC_ACQUIRE);
	const unsigned photosFrame = (static_cast<uint32_t>(photosRole) && fThorNativeCpuCopy && fThorObserveFrames && desktop) ?
	    fThorPhotosSamples.select(photosRole, micros(enqueued), micros(ready)) : 0;
	unsigned photosMask = 0;
	uint32_t photosFormat = 0, photosStride = 0;
	bool photosExact = false;
	ThorPhotosTopSample photosTop;
	if (photosFrame) {
		if (base) {
			photosFormat = base->info.pixelFormat;
			photosStride = base->info.bytesPerRow;
		}
		for (unsigned layer = 0; layer < SWAP_LAYERS; ++layer) {
			if (swapWord(swap, SWAP_SURFACE(layer))) photosMask |= 1u << layer;
		}
		photosExact = photosMask == 1 && canDrawLinearBGRA(base) && !gpuFrame &&
		    fPanelWidth == 1440 && fPanelHeight == 3200 && fRowBytes == 5760 &&
		    base->info.width >= fPanelWidth && base->info.height >= fPanelHeight &&
		    ((reinterpret_cast<uintptr_t>(base->pixels()) | reinterpret_cast<uintptr_t>(fBase) |
		    base->info.bytesPerRow) & 3u) == 0 &&
		    !source[0] && !source[1] && !destination[0] && !destination[1] &&
		    source[2] == 1440 && source[3] == 3200 && destination[2] == 1440 && destination[3] == 3200;
		if (photosExact) {
			photosTop.seedBefore = __atomic_load_n(&base->shared()->seed, __ATOMIC_RELAXED);
			photosTop.observe(base->pixels(), base->info.bytesPerRow, nullptr, 0);
		}
	}
#endif
'''
        sub(a,start+a)
        a='''	drawn = mach_absolute_time();
#if XNU_PONG_ADRENO_PLATFORM
	thorPresentStage(ThorPresentPhase::Finish);'''
        sub(a,a+'''
	const bool photosReport = photosFrame &&
	    photosRole == __atomic_load_n(&gThorPhotosRole, __ATOMIC_ACQUIRE);
	if (photosReport && photosExact) {
		photosTop.observe(base->pixels(), base->info.bytesPerRow, fBase, fRowBytes);
		photosTop.seedAfter = __atomic_load_n(&base->shared()->seed, __ATOMIC_RELAXED);
	}''')
        a='''	readers.release();
	thorPresentStage(ThorPresentPhase::Finish);'''
        sub(a,a+'''
	if (photosReport && photosRole == __atomic_load_n(&gThorPhotosRole, __ATOMIC_ACQUIRE)) {
		IOLog("THOR PHOTO COPY V207: at_us=%llu foreground_ms=%u pid=%u frame=%u swap=%u "
		    "mask=%#x set=%#x sid=%u format=%#x stride=%u src=%d,%d,%d,%d dst=%d,%d,%d,%d "
		    "samples=%u source_changed=%u destination_mismatch=%u seed_changed=%u\\n",
		    micros(drawn), static_cast<uint32_t>(photosRole >> 32), static_cast<uint32_t>(photosRole),
		    photosFrame, swapID, photosMask, set, baseSurface, photosFormat,
		    photosStride, source[0], source[1], source[2], source[3],
		    destination[0], destination[1], destination[2], destination[3],
		    photosExact ? ThorPhotosTopSample::Rows * ThorPhotosTopSample::Cols : 0,
		    photosTop.changed, photosTop.mismatch, photosTop.seedBefore != photosTop.seedAfter ? 1u : 0u);
	}''')
    else:
        a='''			printf("THOR APP ROLE V205: at_us=%llu pid=%d foreground=%u name=%s\\n",
			    (unsigned long long)(ns / 1000), pid,
			    proc_get_effective_task_policy(task, TASK_POLICY_ROLE) ==
			    TASK_FOREGROUND_APPLICATION ? 1u : 0u, name);'''
        sub(a,'''			const bool foreground = proc_get_effective_task_policy(task, TASK_POLICY_ROLE) ==
			    TASK_FOREGROUND_APPLICATION;
			extern void thor_photos_role_observed(uint32_t, bool, uint64_t) __attribute__((weak_import));
			if (thor_photos_role_observed && strcmp(name, "Photos") == 0) {
				thor_photos_role_observed((uint32_t)pid, foreground, ns / 1000);
			}
			printf("THOR APP ROLE V205: at_us=%llu pid=%d foreground=%u name=%s\\n",
			    (unsigned long long)(ns / 1000), pid, foreground ? 1u : 0u, name);''')
    src=out/base.name;src.write_text(s)
    patch+=''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True),'a/'+rel,'b/'+rel))
(out/'0001-sample-photos-top-band.patch').write_text(patch)
print('patch',hashlib.sha256(patch.encode()).hexdigest(),flush=True)
for rel in rep:
    base=tree/'.cache/xnu-work'/rel;src=out/base.name
    objdir=tree/'build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG'
    suffix='cpo' if rel.endswith('.cpp') else 'o'
    rec=next(objdir.rglob(src.stem+'.'+suffix+'.json'))
    db=json.loads(rec.read_text().strip().rstrip(','))
    args=list(db['arguments']);args[1:1]=['-iquote',str(base.parent)];args[args.index(db['file'])]=str(src);args[args.index('-o')+1]=str(out/(src.stem+'.o'))
    for flag in ['-MF','-MJ','-MT','-MMD','-MD']:
        if flag in args:
            i=args.index(flag);del args[i:i+(2 if flag in ('-MF','-MJ','-MT') else 1)]
    with (out/(src.stem+'-compile.log')).open('w') as log:
        subprocess.run(args,cwd=db['directory'],stdout=log,stderr=subprocess.STDOUT,check=True)
    print('compiled',src.name,flush=True)
