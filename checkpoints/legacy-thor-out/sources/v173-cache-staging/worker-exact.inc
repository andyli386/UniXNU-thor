namespace {
struct ParallelCacheWork {
    const NativeAdrenoPhysicalSpan *spans;
    size_t count,start,end;
    NativeAdrenoCacheOperation operation;
    uint64_t batches=0;
    IOReturn status=kIOReturnNotReady;
    bool indexed=false,claimed=false,done=false;
};
IOLock *parallelCacheLock=nullptr;
thread_call_t parallelCacheCall=nullptr;
// Protected by parallelCacheLock. A caller keeps this stack record and
// the pinned pages alive until the helper signals after its final DSB.
ParallelCacheWork *parallelCacheWork=nullptr;

void maintainOnCacheWorker(thread_call_param_t,thread_call_param_t)
{
    IOLockLock(parallelCacheLock);
    auto *work=parallelCacheWork;
    if(!work || work->claimed) {
        IOLockUnlock(parallelCacheLock);
        return;
    }
    work->claimed=true;
    IOLockUnlock(parallelCacheLock);

    const auto status=maintainPhysicalRange(work->spans,work->count,work->start,work->end,
        work->operation,work->batches,work->indexed);
    IOLockLock(parallelCacheLock);
    work->status=status;
    work->done=true;
    IOLockWakeup(parallelCacheLock,&work->done,true);
    IOLockUnlock(parallelCacheLock);
}
}

bool NativeAdrenoStartParallelCacheWorker()
{
    auto *lock=IOLockAlloc();
    if(!lock)return false;
    const auto call=thread_call_allocate_with_options(maintainOnCacheWorker,nullptr,
        THREAD_CALL_PRIORITY_KERNEL_HIGH,THREAD_CALL_OPTIONS_ONCE);
    if(!call) {
        IOLockFree(lock);
        return false;
    }
    parallelCacheLock=lock;
    parallelCacheCall=call;
    return true;
}

static bool tryMaintainParallel(const NativeAdrenoPhysicalSpan *spans,size_t count,
    size_t offset,size_t bytes,NativeAdrenoCacheOperation op,uint64_t &batches,IOReturn &status,
    bool &workerUsed,bool indexed)
{
    if(!parallelCacheCall || !IOLockTryLock(parallelCacheLock))return false;
    if(parallelCacheWork) {
        IOLockUnlock(parallelCacheLock);
        return false;
    }
    const size_t split=offset+((bytes/2)/kPhysicalBatchBytes)*kPhysicalBatchBytes;
    ParallelCacheWork work{spans,count,split,offset+bytes,op};
    work.indexed=indexed;
    // Complete preceding CPU writes before issuing CMO from another core.
    __asm__ volatile("dsb sy":::"memory");
    parallelCacheWork=&work;
    (void)thread_call_enter(parallelCacheCall);
    IOLockUnlock(parallelCacheLock);

    status=maintainPhysicalRange(spans,count,offset,split,op,batches,indexed);
    IOLockLock(parallelCacheLock);
    if(!work.claimed) {
        // The worker has not started. Finish locally to bound dispatch delay.
        // A late callback sees no job (or a different caller's current job).
        parallelCacheWork=nullptr;
        IOLockUnlock(parallelCacheLock);
        const auto tail=maintainPhysicalRange(spans,count,split,offset+bytes,op,batches,indexed);
        if(!status)status=tail;
        return true;
    }
    // Even an error on the first half must drain the remote CMO.
    while(!work.done)IOLockSleep(parallelCacheLock,&work.done,THREAD_UNINT);
    parallelCacheWork=nullptr;
    IOLockUnlock(parallelCacheLock);
    workerUsed=true;
    batches+=work.batches;
    if(!status)status=work.status;
    return true;
}

IOReturn NativeAdrenoMaintainPhysicalSpans(const NativeAdrenoPhysicalSpan *spans,size_t count,size_t offset,size_t bytes,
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
    const uint64_t began=mach_absolute_time();
    uint64_t batches=0;
    IOReturn status=kIOReturnSuccess;
    bool workerUsed=false;
    // Only prepared imports with validated, physically disjoint aperture spans
    // opt in. Other callers keep the single-lane cache walk.
    const bool attempted=preparedBytes && bytes>=16u*1024u*1024u &&
        tryMaintainParallel(spans,count,offset,bytes,op,batches,status,workerUsed,indexed);
    if(!attempted)status=maintainPhysicalRange(spans,count,offset,offset+bytes,op,batches,indexed);
    if(status)return status;
    __atomic_fetch_add(&native_adreno_cache_batches[0],1,__ATOMIC_RELAXED);
    __atomic_fetch_add(&native_adreno_cache_batches[1],batches,__ATOMIC_RELAXED);
    __atomic_fetch_add(&native_adreno_cache_batches[2],bytes/4096,__ATOMIC_RELAXED);
    noteMaintenance(began,bytes);
    if(attempted) {
        static uint64_t attempts,assisted;
        const uint64_t sample=__atomic_add_fetch(&attempts,1,__ATOMIC_RELAXED);
        if(workerUsed)__atomic_fetch_add(&assisted,1,__ATOMIC_RELAXED);
        if(sample<=6 || (sample%1024)==0) {
            uint64_t elapsed=0;
            absolutetime_to_nanoseconds(mach_absolute_time()-began,&elapsed);
            IOLog("PONG GPU CACHE WORKER: samples=%llu assisted=%llu bytes=%zu worker=%u elapsed_us=%llu indexed_v166=%u\n",
                (unsigned long long)sample,(unsigned long long)__atomic_load_n(&assisted,__ATOMIC_RELAXED),
                bytes,workerUsed?1u:0u,(unsigned long long)(elapsed/1000),indexed?1u:0u);
        }
    }
    return kIOReturnSuccess;
}

static void publish_for_test(bool thor)
{
    if(thor) {
        unsigned parallel_cache=0;
        const bool requested=PE_parse_boot_argn("pong_gpu_cache_parallel",&parallel_cache,sizeof parallel_cache) &&
            parallel_cache==1;
        // Use the existing synchronous cache walk unless parallel dispatch is
        // explicitly requested. Once claimed, worker CMO must finish before
        // the caller can release its stack record or the pinned memory.
        const bool ready=requested && NativeAdrenoStartParallelCacheWorker();
        IOLog("PONG GPU CACHE WORKER V173: mode=%s requested=%u\n",
            ready?"parallel":"single",requested?1u:0u);
    }
}
