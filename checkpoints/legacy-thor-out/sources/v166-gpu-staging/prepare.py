from pathlib import Path
import difflib
import json
import hashlib
import subprocess
import tempfile

stage = Path(__file__).resolve().parent
base = stage.parent / 'v165-graphics-cellular/device/drivers/PongAdreno'
files = {}
def edit(name, old, new):
    path = f'submit/{name}'
    if path not in files:
        source = (base / path).read_text()
        files[path] = [source, source]
    pair = files[path]
    if pair[1].count(old) != 1:
        raise SystemExit(f'Unexpected {path} anchor: {old!r}')
    pair[1] = pair[1].replace(old, new)

cpu = 'NativeAdrenoCpu.cpp'
edit(cpu, '''    size_t position,size_t end,NativeAdrenoCacheOperation op,uint64_t &batches)
{
    size_t at=0;
    while(at<count && position>=spans[at].offset+spans[at].bytes)++at;
''', '''    size_t position,size_t end,NativeAdrenoCacheOperation op,uint64_t &batches,bool indexed)
{
    size_t at=0;
    if(!indexed)
        while(at<count && position>=spans[at].offset+spans[at].bytes)++at;
''')
edit(cpu, '''        for(unsigned pages=0;pages<64 && position<end;++pages,position+=4096) {
            while(at<count && position>=spans[at].offset+spans[at].bytes)++at;
            const auto &span=spans[at];
            const size_t within=position-span.offset;
            vm_offset_t alias=span.aperture;
            if(alias) {
                alias+=within;
            } else {
                const uint64_t physical=span.physical+within;
                // Unknown apertures still take the per-page check, including
                // uncached firmware or spans crossing a direct-map boundary.
                if(!pmap_valid_page(ppnum_t(physical>>12)))continue;
                alias=phystokv(physical);
            }
            if(!alias){__asm__ volatile("dsb sy":::"memory");enable_preemption();return kIOReturnUnsupported;}
            maintainCacheRange(alias, alias + 4096, line, op);
        }
''', '''        const size_t remaining=end-position;
        const size_t limit=position+(remaining<kPhysicalBatchBytes?remaining:kPhysicalBatchBytes);
        if(indexed) {
            // Each span is one wired page, with a complete direct-map alias
            // prepared before publication. Preserve the page order and CMO.
            for(;position<limit;position+=kPhysicalPageBytes) {
                const uintptr_t alias=spans[position/kPhysicalPageBytes].aperture;
                maintainCacheRange(alias,alias+kPhysicalPageBytes,line,op);
            }
        } else {
            for(;position<limit;position+=kPhysicalPageBytes) {
                while(at<count && position>=spans[at].offset+spans[at].bytes)++at;
                const auto &span=spans[at];
                const size_t within=position-span.offset;
                vm_offset_t alias=span.aperture;
                if(alias) {
                    alias+=within;
                } else {
                    const uint64_t physical=span.physical+within;
                    // Unknown apertures still take the per-page check,
                    // including uncached firmware or direct-map boundaries.
                    if(!pmap_valid_page(ppnum_t(physical>>12)))continue;
                    alias=phystokv(physical);
                }
                if(!alias){__asm__ volatile("dsb sy":::"memory");enable_preemption();return kIOReturnUnsupported;}
                maintainCacheRange(alias,alias+kPhysicalPageBytes,line,op);
            }
        }
''')
edit(cpu, '    bool claimed=false,done=false;','    bool indexed=false,claimed=false,done=false;')
edit(cpu, '        work->operation,work->batches);','        work->operation,work->batches,work->indexed);')
edit(cpu, '    bool &workerUsed)\n','    bool &workerUsed,bool indexed)\n')
edit(cpu, '    ParallelCacheWork work{spans,count,split,offset+bytes,op};','    ParallelCacheWork work{spans,count,split,offset+bytes,op};\n    work.indexed=indexed;')
edit(cpu, '    status=maintainPhysicalRange(spans,count,offset,split,op,batches);','    status=maintainPhysicalRange(spans,count,offset,split,op,batches,indexed);')
edit(cpu, 'const auto tail=maintainPhysicalRange(spans,count,split,offset+bytes,op,batches);','const auto tail=maintainPhysicalRange(spans,count,split,offset+bytes,op,batches,indexed);')
edit(cpu, '''IOReturn NativeAdrenoMaintainPhysicalSpans(const NativeAdrenoPhysicalSpan *spans,size_t count,size_t offset,size_t bytes,NativeAdrenoCacheOperation op,bool parallel)
{
    if(!spans || !count || !bytes || ((offset|bytes)&4095) || offset>SIZE_MAX-bytes ||
       op<NativeAdrenoClean || op>NativeAdrenoInvalidate)return kIOReturnBadArgument;
    uint64_t covered=0;
    for(size_t i=0;i<count;++i) {
        const auto &s=spans[i];
        if(s.offset!=covered || !s.physical || !s.bytes || ((s.physical|s.bytes)&4095) ||
           s.physical>UINT64_MAX-s.bytes || covered>UINT64_MAX-s.bytes)return kIOReturnBadArgument;
        covered+=s.bytes;
    }
    if(offset>covered || bytes>covered-offset)return kIOReturnBadArgument;
''', '''IOReturn NativeAdrenoMaintainPhysicalSpans(const NativeAdrenoPhysicalSpan *spans,size_t count,size_t offset,size_t bytes,
    NativeAdrenoCacheOperation op,size_t preparedBytes)
{
    if(!spans || !count || !bytes || ((offset|bytes|preparedBytes)&4095) || offset>SIZE_MAX-bytes ||
       op<NativeAdrenoClean || op>NativeAdrenoInvalidate)return kIOReturnBadArgument;
    if(preparedBytes && (offset>preparedBytes || bytes>preparedBytes-offset ||
       count>preparedBytes/kPhysicalPageBytes))return kIOReturnBadArgument;
    // Task import preparation already scoped a complete, pinned, disjoint
    // alias layout. If each span describes one page, cache maintenance can
    // use the immutable aperture table directly without repeating that walk.
    const bool indexed=preparedBytes && count==preparedBytes/kPhysicalPageBytes;
    if(!indexed) {
        uint64_t covered=0;
        for(size_t i=0;i<count;++i) {
            const auto &s=spans[i];
            if(s.offset!=covered || !s.physical || !s.bytes || ((s.physical|s.bytes)&4095) ||
               s.physical>UINT64_MAX-s.bytes || covered>UINT64_MAX-s.bytes)return kIOReturnBadArgument;
            covered+=s.bytes;
        }
        if(offset>covered || bytes>covered-offset)return kIOReturnBadArgument;
    }
''')
edit(cpu, '''    const bool attempted=parallel && bytes>=16u*1024u*1024u &&
        tryMaintainParallel(spans,count,offset,bytes,op,batches,status,workerUsed);
    if(!attempted)status=maintainPhysicalRange(spans,count,offset,offset+bytes,op,batches);
''', '''    const bool attempted=preparedBytes && bytes>=16u*1024u*1024u &&
        tryMaintainParallel(spans,count,offset,bytes,op,batches,status,workerUsed,indexed);
    if(!attempted)status=maintainPhysicalRange(spans,count,offset,offset+bytes,op,batches,indexed);
''')
edit(cpu, '''            IOLog("PONG GPU CACHE WORKER: samples=%llu assisted=%llu bytes=%zu worker=%u elapsed_us=%llu\\n",
                (unsigned long long)sample,(unsigned long long)__atomic_load_n(&assisted,__ATOMIC_RELAXED),
                bytes,workerUsed?1u:0u,(unsigned long long)(elapsed/1000));
''', '''            IOLog("PONG GPU CACHE WORKER: samples=%llu assisted=%llu bytes=%zu worker=%u elapsed_us=%llu indexed_v166=%u\\n",
                (unsigned long long)sample,(unsigned long long)__atomic_load_n(&assisted,__ATOMIC_RELAXED),
                bytes,workerUsed?1u:0u,(unsigned long long)(elapsed/1000),indexed?1u:0u);
''')
edit('NativeAdrenoMemory.h', '''    NativeAdrenoCacheOperation,bool allow_parallel=false);''',
    '''    NativeAdrenoCacheOperation,size_t prepared_bytes=0);''')
edit('NativeAdrenoMemory.h', '''IOReturn NativeAdrenoMaintainPhysicalSpans(''',
    '''/* A nonzero prepared_bytes is reserved for an immutable task-import
 * backing already validated for parallel cache maintenance. */
IOReturn NativeAdrenoMaintainPhysicalSpans(''')
edit('NativeAdrenoMemory.cpp', '''    return NativeAdrenoMaintainPhysicalSpans(spans_,span_count_,offset,bytes,op,parallel_cache_);''',
    '''    return NativeAdrenoMaintainPhysicalSpans(spans_,span_count_,offset,bytes,op,parallel_cache_?bytes_:0);''')
patch = stage / 'gpu166-indexed-import-cache.patch'
patch.write_text(''.join(
    ''.join(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                'a/'+path, 'b/'+path))
    for path,(before,after) in files.items()))
with tempfile.TemporaryDirectory(prefix='apply-', dir=stage) as directory:
    check = Path(directory)
    for path,(before,after) in files.items():
        (check / path).parent.mkdir(parents=True, exist_ok=True)
        (check / path).write_text(before)
    subprocess.run(['/usr/bin/git','apply','--whitespace=error','--check',str(patch)], cwd=check, check=True)
    subprocess.run(['/usr/bin/git','apply','--whitespace=error',str(patch)], cwd=check, check=True)
    for path,(_, after) in files.items():
        assert (check / path).read_text()==after

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

receipt = {
    'before': {name:digest(pair[0]) for name,pair in files.items()},
    'after': {name:digest(pair[1]) for name,pair in files.items()},
    'patch': digest(patch.read_text()),
}
(stage / 'source-hashes.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(patch, '\nChecked', len(files), 'isolated source changes', flush=True)
