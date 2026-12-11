from pathlib import Path
import difflib, json, subprocess
p=Path(__file__).resolve().parent
b=p.parent/'v225-unified/build-tree';path='iokit/Kernel/MiniIOMobileFramebuffer.cpp';src=b/'.cache/xnu-work'/path
old=(p.parent/'v226-display-work/MiniIOMobileFramebuffer.cpp').read_text()
def rep(s,a,b):
 assert s.count(a)==1, a
 return s.replace(a,b)
new=rep(old,'void readPpDone(vm_offset_t intf, Phase &phase) const {','static void readPpDone(const ThorDpuMappings &map, vm_offset_t intf, Phase &phase) {')
begin=new.index('static void readPpDone');end=new.index('\n\tbool readPhase',begin)
method=new[begin:end].replace('map->','map.')
method=rep(method,'''		// and uses 0x10000 for split-link PP0/PP1. Read only when
		// the second selector repeats the primary or is disconnected.''','''		// and uses 0x10000 for split-link PP0/PP1. The two PP_DONE
		// bits for that route share the same interrupt/status bank.''')
method=rep(method,'''		if ((phase.mux & ~Selectors) || primary >= 6 ||
		    (secondary != primary && secondary != 0xf)) return;''','''		const bool split01 = phase.mux == 0x10000;
		if ((phase.mux & ~Selectors) || primary >= 6 ||
		    (!split01 && secondary != primary && secondary != 0xf)) return;''')
method=rep(method,'const uint32_t mask = 1u << (highBank ? 26 + primary : 8 + primary);','const uint32_t mask = split01 ? (3u << 8) : 1u << (highBank ? 26 + primary : 8 + primary);')
new=new[:begin]+method+new[end:]
new=rep(new,'readPpDone(intf, phase);','readPpDone(*map, intf, phase);')
new=rep(new,'uint32_t active, fetch, flush, source[2], config, frame, tear;','uint32_t active, fetch, flush, source[2], config, frame, tear;\n\tThorDpuPhaseAudit::Phase pp;\n\tbool ppSample;')
new=rep(new,'thorScanoutSnapshot(const ThorDpuMappings &map, ThorScanoutSnapshot &s)','thorScanoutSnapshot(const ThorDpuMappings &map, ThorScanoutSnapshot &s, bool inspectPp)')
new=rep(new,'s.tear = thorDpuRead(intf + 0x298);\n\treturn "sampled";','''s.tear = thorDpuRead(intf + 0x298);
	if (inspectPp && s.config == kThorRefreshEachTe && thorDpuClocksReady(map, false)) {
		ThorDpuPhaseAudit::readPpDone(map, intf, s.pp);
		s.ppSample = true;
	}
	return "sampled";''')
new=rep(new,'\tuint64_t last = 0;\n\tuint64_t previousWritten','\tunsigned ppSamples = 0;\n\tuint64_t last = 0;\n\tuint64_t previousWritten')
new=rep(new,'state = thorScanoutSnapshot(map, sample);','state = thorScanoutSnapshot(map, sample, ppSamples < 12);')
new=rep(new,'\t\t\t// Neither the INTF counter nor VIG addresses acknowledge a swap.','''			if (sample.ppSample) {
				++ppSamples;
				IOLog("THOR DPU V226 PP_DONE: at_us=%llu frame=%u revision=%#x mux=%#x "
				    "bank=%u mask=%#x pending=%#x enabled=%#x mode=level-only qualified=0\\n",
				    thorSwitcherMicros(now), sample.frame, sample.pp.revision, sample.pp.mux,
				    sample.pp.doneBank, sample.pp.doneMask, sample.pp.doneLevel, sample.pp.doneEnable);
			}
			// Neither the INTF counter nor VIG addresses acknowledge a swap.''')
(p/'MiniIOMobileFramebuffer.cpp').write_text(new)
(p/'thor-observe-pp01-v226.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+path,'b/'+path)))
r=json.loads(next((b/'build/xnu/ios-obj').glob('DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json')).read_text().strip().removesuffix(','))
cmd=r['arguments'].copy();cmd[cmd.index(str(src))]=str(p/'MiniIOMobileFramebuffer.cpp');cmd[cmd.index('-o')+1]=str(p/'MiniIOMobileFramebuffer.cpo');cmd+=['-iquote',str(src.parent)]
for key,ext in [('-MF','d'),('-MJ','json')]:
 if key in cmd:cmd[cmd.index(key)+1]=str(p/('compile.'+ext))
with (p/'compile.log').open('w') as f:rc=subprocess.run(cmd,cwd=r['directory'],stdout=f,stderr=f).returncode
(p/'compile.status').write_text(str(rc)+'\n')
if rc:raise SystemExit(rc)
