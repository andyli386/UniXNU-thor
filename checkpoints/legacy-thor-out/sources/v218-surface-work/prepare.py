from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
def rep(s,old,new):
    assert s.count(old)==1,old
    return s.replace(old,new)
def edit(name,changes):
    s=(p/'base/submit'/name).read_text()
    for a,b in changes:s=rep(s,a,b)
    (p/'candidate/submit'/name).write_text(s)
    path='device/drivers/PongAdreno/submit/'+name
    return ''.join(difflib.unified_diff((p/'base/submit'/name).read_text().splitlines(True),s.splitlines(True),'a/'+path,'b/'+path))
patch=edit('NativeAdrenoMemory.h',[
  ('bool read_only=false,parallel_cache=false;', 'bool read_only=false,prepared_cache=false,parallel_cache=false;'),
  ('backing already validated for parallel cache maintenance.', 'backing with a validated direct-map alias for every page. Only a\n * separately proven disjoint backing may run on two CPUs.'),
  ('NativeAdrenoCacheOperation,size_t prepared_bytes=0);','NativeAdrenoCacheOperation,size_t prepared_bytes=0,bool parallel_disjoint=false);'),
  ('bool NativeAdrenoStartParallelCacheWorker();','bool NativeAdrenoStartParallelCacheWorker();\nbool NativeAdrenoParallelCacheWorkerReady();'),
  ('bool parallel_cache_=false;', 'bool prepared_cache_=false,parallel_cache_=false;')])
patch+=edit('NativeAdrenoMemory.cpp',[
  ('static bool canMaintainImportInParallel(const NativeAdrenoTaskPages &pages,size_t aliasPages)\n{\n    if(pages.bytes<16u*1024u*1024u || aliasPages!=pages.bytes/4096 ||\n        !pages.span_count || pages.span_count>UINT32_MAX)return false;', 'static bool importSpansDisjoint(const NativeAdrenoTaskPages &pages)\n{'),
  ('    pages.parallel_cache=canMaintainImportInParallel(pages,aliasPages);','''    // Serial maintenance visits every alias in logical order, including repeats.
    // A physical overlap matters only if two CPU lanes can touch it concurrently.
    pages.prepared_cache=bytes>=16u*1024u*1024u && aliasPages==bytes/4096 &&
        pages.span_count && pages.span_count<=UINT32_MAX;
    pages.parallel_cache=pages.prepared_cache && NativeAdrenoParallelCacheWorkerReady() &&
        importSpansDisjoint(pages);'''),
  ('total_pages=%zu parallel=%u\\n','total_pages=%zu prepared=%u parallel=%u\\n'),
  ('bytes/4096,pages.parallel_cache?1u:0u);','bytes/4096,pages.prepared_cache?1u:0u,pages.parallel_cache?1u:0u);'),
  ('    parallel_cache_=pages->parallel_cache;', '    prepared_cache_=pages->prepared_cache;\n    parallel_cache_=pages->parallel_cache;'),
  ('    parallel_cache_=false;', '    prepared_cache_=false;\n    parallel_cache_=false;'),
  ('bytes,op,parallel_cache_?bytes_:0);','bytes,op,prepared_cache_?bytes_:0,parallel_cache_);')])
patch+=edit('NativeAdrenoCpu.cpp',[
 ('    parallelCacheCall=call;', '    __atomic_store_n(&parallelCacheCall,call,__ATOMIC_RELEASE);'),
 ('static bool tryMaintainParallel(','''bool NativeAdrenoParallelCacheWorkerReady()
{
    return __atomic_load_n(&parallelCacheCall,__ATOMIC_ACQUIRE)!=nullptr;
}

static bool tryMaintainParallel('''),
 ('    if(!parallelCacheCall || !IOLockTryLock(parallelCacheLock))return false;', '    const auto call=__atomic_load_n(&parallelCacheCall,__ATOMIC_ACQUIRE);\n    if(!call || !IOLockTryLock(parallelCacheLock))return false;'),
 ('    (void)thread_call_enter(parallelCacheCall);','    (void)thread_call_enter(call);'),
 ('NativeAdrenoCacheOperation op,size_t preparedBytes)\n{','NativeAdrenoCacheOperation op,size_t preparedBytes,bool parallelDisjoint)\n{'),
 ('already scoped a complete, pinned, disjoint','already scoped a complete, pinned'),
 ('const bool attempted=preparedBytes && bytes>=','const bool attempted=parallelDisjoint && preparedBytes && bytes>=')])
(p/'v218-serial-import-preparation.patch').write_text(patch)
