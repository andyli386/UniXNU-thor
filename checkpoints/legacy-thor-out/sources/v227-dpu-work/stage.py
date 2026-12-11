from pathlib import Path
import difflib, json, subprocess
work = Path(__file__).resolve().parent
build = work.parent / 'v226-unified/build-tree'
rel = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
src = build / '.cache/xnu-work' / rel
before = src.read_text()
def once(s, old, new):
    if s.count(old) != 1:
        raise ValueError(old)
    return s.replace(old,new)
s = once(before,'static uint64_t gThorFrameEnqueues, gThorFrameWritebacks;', 'static uint64_t gThorFrameEnqueues, gThorFrameWritebacks;\nstatic uint64_t gThorBaseRasterized, gThorBaseSkipped;')
s = once(s, 'void drawLayer(MiniIOSurface', 'bool drawLayer(MiniIOSurface')
off = s.index('void\nIOMobileFramebuffer::drawLayer(')
end = s.index('\n}\n',off) + 2
body = s[off:end]
assert body.count('return;') == 6
body = once(body,'void\nIOMobileFramebuffer::drawLayer(', 'bool\nIOMobileFramebuffer::drawLayer(')
body = body.replace('return;', 'return false;')
assert body.count('drawRows(&job, visibleY0, visibleY1, fBlendRow);\n\t\treturn false;') == 2
body = body.replace('drawRows(&job, visibleY0, visibleY1, fBlendRow);\n\t\treturn false;', 'drawRows(&job, visibleY0, visibleY1, fBlendRow);\n\t\treturn true;')
body = body[:-1] + '\treturn true;\n}'
s = s[:off]+body+s[end:]
s = once(s, 'bool gpuFrame=false;', 'bool cpuBaseRaster __unused = false;\n\tbool gpuFrame=false;')
s = once(s,'\t\t\t\tdrawLayer(s, src, dst);', '\t\t\t\tconst bool rasterized = drawLayer(s, src, dst);\n\t\t\t\tif (layer == 0) cpuBaseRaster = rasterized;')
s = once(s,'\t\t__atomic_fetch_add(&gThorFrameWritebacks, 1, __ATOMIC_RELAXED);','''		if (fThorNativeCpuCopy && !gpuFrame && !fDiff) {
			// Only count completion of the native CPU base layer here.
			// A successful draw says nothing about content changes or physical presentation.
			uint64_t *counter = cpuBaseRaster ? &gThorBaseRasterized : &gThorBaseSkipped;
			__atomic_fetch_add(counter, 1, __ATOMIC_RELAXED);
		}
		__atomic_fetch_add(&gThorFrameWritebacks, 1, __ATOMIC_RELAXED);''')
s = once(s, '"swap=%u phase=%u enqueued=%llu written=%llu\\n",', '"swap=%u phase=%u enqueued=%llu written=%llu raster=%llu skipped=%llu\\n",')
s = once(s, 'static_cast<unsigned long long>(written));','''static_cast<unsigned long long>(written),
			    static_cast<unsigned long long>(__atomic_load_n(&gThorBaseRasterized, __ATOMIC_RELAXED)),
			    static_cast<unsigned long long>(__atomic_load_n(&gThorBaseSkipped, __ATOMIC_RELAXED)));''')
(work/'MiniIOMobileFramebuffer.cpp').write_text(s)
(work/'thor-base-raster-receipt.patch').write_text(''.join(difflib.unified_diff(before.splitlines(True),s.splitlines(True),'a/'+rel,'b/'+rel)))
db = next((build/'build/xnu/ios-obj').glob('DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json'))
r=json.loads(db.read_text().strip().removesuffix(','))
cmd=r['arguments'].copy()
idx=next(i for i,arg in enumerate(cmd) if arg.endswith('/'+rel))
cmd[idx]=str(work/'MiniIOMobileFramebuffer.cpp')
cmd[cmd.index('-o')+1]=str(work/'MiniIOMobileFramebuffer.cpo')
cmd+=['-iquote',str(src.parent)]
for key,ext in [('-MF','d'),('-MJ','json')]:
    if key in cmd: cmd[cmd.index(key)+1]=str(work/('compile.'+ext))
with (work/'compile.log').open('w') as log:
    rcode=subprocess.run(cmd,cwd=r['directory'],stdout=log,stderr=log).returncode
(work/'compile.status').write_text(str(rcode)+'\n')
raise SystemExit(rcode)
