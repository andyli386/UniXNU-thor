from pathlib import Path
import difflib,json,subprocess
p=Path(__file__).resolve().parent
b=p.parent/'v225-unified/build-tree'
path='iokit/Kernel/MiniIOMobileFramebuffer.cpp'
src=b/'.cache/xnu-work'/path
old=src.read_text()
def once(s,a,b):
 assert s.count(a)==1,a
 return s.replace(a,b)
guard='#if XNU_PONG_ADRENO_PLATFORM && defined(__aarch64__) && defined(__ARM_NEON)'
new=once(old,'bool            filter, unscaled, nearestThreeToTwo, areaThreeToTwo;','bool            filter, unscaled, nearestThreeToTwo, areaThreeToTwo;\n'+guard+'\n\tbool            thorNativeCopy;\n#endif')
gate='''fThorNativeCpuCopy && job->unscaled && sx == 0 && sy == 0 && px0 == 0 && py0 == 0 &&
	    sw == 1440 && sh == 3200 && fPanelWidth == 1440 && fPanelHeight == 3200 &&
	    (stride == 5888 || stride == 5760) && fRowBytes == 5760 &&
	    ((reinterpret_cast<uintptr_t>(pixels) | reinterpret_cast<uintptr_t>(fBase)) & 15) == 0'''
new=once(new,'if ('+gate+') {','if (job->thorNativeCopy) {')
new=once(new,'\tjob.filter = filter;','\tjob.filter = filter;\n'+guard+'\n\tjob.thorNativeCopy = '+gate.replace('job->unscaled','job.unscaled').replace('stride ==','job.stride ==').replace('(pixels)','(job.pixels)')+';\n#endif')
new=once(new,'static constexpr int32_t kHelperRowGrain = 256;','static constexpr int32_t kHelperRowGrain = 256;\n'+guard+'\nstatic constexpr int32_t kThorNativeRowGrain = 64;\n#endif')
key='''	while (fHelperNextRow < fHelperEndRow) {'''
body='''	/* The native row job covers exactly 3200 rows. Admission and completion
	 * still use fHelperLock, so the presenter owns the job and reader until
	 * every participating helper has finished. Only the row cursor is shared
	 * inside the copy loop. Independent claims need no ordering. */
	if (job->thorNativeCopy) {
		const int32_t end = fHelperEndRow;
		IOLockUnlock(fHelperLock);
		for (;;) {
			const int32_t first = __atomic_fetch_add(&fHelperNextRow, kThorNativeRowGrain, __ATOMIC_RELAXED);
			if (first >= end) break;
			const int32_t remaining = end - first;
			drawRows(job, first, first + (remaining < kThorNativeRowGrain ? remaining : kThorNativeRowGrain), blendRow);
		}
		IOLockLock(fHelperLock);
		return;
	}'''
new=once(new,key,guard+'\n'+body+'\n#endif\n'+key)
new=once(new,'if (!fb->fHelperJob || fb->fHelperNextRow >= fb->fHelperEndRow) continue;',
  'if (!fb->fHelperJob || __atomic_load_n(&fb->fHelperNextRow, __ATOMIC_RELAXED) >= fb->fHelperEndRow) continue;')
key='if (fThorNativeCpuCopy) {\n\t\tstatic unsigned reportedBalancedRows;'
native_report='''if (job.thorNativeCopy) {
		static unsigned reportedNativeRows;
		if (!__atomic_load_n(&reportedNativeRows, __ATOMIC_RELAXED) &&
		    !__atomic_exchange_n(&reportedNativeRows, 1u, __ATOMIC_RELAXED)) {
			IOLog("THOR SCANOUT V226: native atomic rows grain=%d threads=%u\\n", kThorNativeRowGrain, fThreads);
		}
	} else'''
new=once(new,'\t'+key,guard+'\n\t'+native_report+'\n#endif\n\t'+key)
(p/'MiniIOMobileFramebuffer.cpp').write_text(new)
(p/'thor-native-atomic-rows-v226.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+path,'b/'+path)))
r=json.loads(next((b/'build/xnu/ios-obj').glob('DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json')).read_text().strip().removesuffix(','))
cmd=r['arguments'].copy();cmd[cmd.index(str(src))]=str(p/'MiniIOMobileFramebuffer.cpp');cmd[cmd.index('-o')+1]=str(p/'MiniIOMobileFramebuffer.cpo')
cmd+=['-iquote',str(src.parent)]
for key,ext in [('-MF','d'),('-MJ','json')]:
 if key in cmd:cmd[cmd.index(key)+1]=str(p/('compile.'+ext))
with (p/'compile.log').open('w') as f:rc=subprocess.run(cmd,cwd=r['directory'],stdout=f,stderr=f).returncode
(p/'compile.status').write_text(str(rc)+'\n')
if rc:raise SystemExit(rc)
