from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
f='submit/NativeAdrenoCpu.cpp'
src=p/'base'/f
s=src.read_text()
needle='''        if(indexed) {
            // Each span is one wired page,'''
new='''        if(indexed && line==64 && op==NativeAdrenoCleanInvalidate) {
            // The current CPU's CTR was sampled after pinning this batch.
            // Keep the 64-byte stride constant for the full-page CMO loop.
            for(;position<limit;position+=kPhysicalPageBytes) {
                const uintptr_t alias=spans[position/kPhysicalPageBytes].aperture;
                if(alias>UINTPTR_MAX-kPhysicalPageBytes)continue;
#pragma clang loop unroll_count(8)
                for(size_t offset=0;offset<kPhysicalPageBytes;offset+=64)
                    maintainCacheLine<NativeAdrenoCleanInvalidate>(alias+offset);
            }
        } else if(indexed) {
            // Each span is one wired page,'''
assert s.count(needle)==1
target=s.replace(needle,new)
start=target.index('template <NativeAdrenoCacheOperation Operation>')
stop=target.index('static inline void maintainCacheRange',start)
old=target[start:stop]
body=old[old.index('        if (Operation'):old.rindex('    }\n}')].rstrip()
body='\n'.join(line[4:] for line in body.splitlines())
helper='template <NativeAdrenoCacheOperation Operation>\nstatic inline void maintainCacheLine(uintptr_t address)\n{\n'+body+'\n}\n\n'
loop=old[:old.index('        if (Operation')]+'        maintainCacheLine<Operation>(address);\n    }\n}\n\n'
target=target[:start]+helper+loop+target[stop:]
(p/'candidate'/f).write_text(target)
name='device/drivers/PongAdreno/'+f
(p/'v220-indexed-page-cache.patch').write_text(''.join(difflib.unified_diff(s.splitlines(True),target.splitlines(True),'a/'+name,'b/'+name)))
