
#include <algorithm>
#include <array>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <vector>

using IOReturn=int;
using vm_offset_t=uintptr_t;
using ppnum_t=uint64_t;
constexpr IOReturn kIOReturnSuccess=0,kIOReturnUnsupported=-1,kIOReturnNotReady=-2,kIOReturnBadArgument=-3;
enum NativeAdrenoCacheOperation {NativeAdrenoClean,NativeAdrenoCleanInvalidate,NativeAdrenoInvalidate};
struct NativeAdrenoPhysicalSpan {uint64_t offset,physical,bytes;uintptr_t aperture=0;};
enum class Kind {Begin,End,Barrier,Range};
struct Event {
    Kind kind;
    uintptr_t address=0,end=0;
    size_t line=0;
    NativeAdrenoCacheOperation op=NativeAdrenoClean;
    bool operator==(const Event &other) const {
        return kind==other.kind && address==other.address && end==other.end && line==other.line && op==other.op;
    }
};
std::vector<Event> events;
uint64_t testCTR=4<<16; // 64 B per line.
uint64_t successes=0,unmappedPage=0,failedPage=0;
unsigned cpuPin=0;
uint64_t native_adreno_cache_batches[3];
void noteMaintenance(uint64_t,size_t){++successes;}
void disable_preemption(){assert(!cpuPin);++cpuPin;events.push_back({Kind::Begin});}
void enable_preemption(){assert(cpuPin==1);--cpuPin;events.push_back({Kind::End});}
void traceBarrier(){events.push_back({Kind::Barrier});}
bool pmap_valid_page(ppnum_t page){return page!=unmappedPage;}
uintptr_t phystokv(uint64_t physical){return (physical>>12)==failedPage?0:physical+0x100000000ull;}
void maintainCacheRange(uintptr_t at,uintptr_t end,size_t line,NativeAdrenoCacheOperation op){
    assert(cpuPin==1);
    assert(line>0&&end-at==4096);
    events.push_back({Kind::Range,at,end,line,op});
}
uint64_t mach_absolute_time(){return 0;}
void absolutetime_to_nanoseconds(uint64_t t,uint64_t *elapsed){*elapsed=t;}
template <typename... Args> void IOLog(const char*,Args...){}

constexpr int THREAD_CALL_PRIORITY_KERNEL_HIGH=0,THREAD_CALL_OPTIONS_ONCE=0,THREAD_UNINT=0;
struct IOLock {bool locked=false;};
using thread_call_param_t=void *;
struct Call {void (*fn)(void*,void*)=nullptr; bool pending=false;};
using thread_call_t=Call *;
static bool runHelper=false;
static thread_call_t pending=nullptr;
IOLock *IOLockAlloc(){return new IOLock;}
void IOLockFree(IOLock *lock){delete lock;}
void IOLockLock(IOLock *lock){assert(!lock->locked);lock->locked=true;}
bool IOLockTryLock(IOLock *lock){if(lock->locked)return false;lock->locked=true;return true;}
void IOLockUnlock(IOLock *lock){
    assert(lock->locked);lock->locked=false;
    if(pending && runHelper){
        auto *call=pending;pending=nullptr;
        call->pending=false;call->fn(nullptr,nullptr);
    }
}
void IOLockSleep(IOLock*,bool*,int){assert(false);} // deterministic helper runs at publication.
void IOLockWakeup(IOLock*,bool*,bool){}
thread_call_t thread_call_allocate_with_options(void(*fn)(void*,void*),void*,int,int){
    return new Call{fn};
}
bool thread_call_enter(thread_call_t call){assert(!pending);pending=call;call->pending=true;return false;}
void flushPending(){if(pending){auto *c=pending;pending=nullptr;c->pending=false;c->fn(nullptr,nullptr);}}

namespace old {
static constexpr size_t kPhysicalPageBytes=4096;
static constexpr size_t kPhysicalBatchBytes=64*kPhysicalPageBytes;

static IOReturn maintainPhysicalRange(const NativeAdrenoPhysicalSpan *spans,size_t count,
    size_t position,size_t end,NativeAdrenoCacheOperation op,uint64_t &batches,bool indexed)
{
    size_t at=0;
    if(!indexed)
        while(at<count && position>=spans[at].offset+spans[at].bytes)++at;
    while(position<end) {
        // A fragmented IOSurface may have thousands of one-page spans.
        // Keep the same cache operations, but complete a bounded 64-page
        // batch across span boundaries, rather than one DSB pair per span.
        disable_preemption();uint64_t ctr;ctr=testCTR;
        const size_t line=(size_t)4<<((ctr>>16)&15);
        if(line>4096){enable_preemption();return kIOReturnUnsupported;}
        traceBarrier();
        const size_t remaining=end-position;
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
                if(!alias){traceBarrier();enable_preemption();return kIOReturnUnsupported;}
                maintainCacheRange(alias,alias+kPhysicalPageBytes,line,op);
            }
        }
        traceBarrier();enable_preemption();++batches;
    }
    return kIOReturnSuccess;
}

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
    traceBarrier();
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
            IOLog("mock cache worker: samples=%llu assisted=%llu bytes=%zu worker=%u elapsed_us=%llu indexed_v166=%u\n",
                (unsigned long long)sample,(unsigned long long)__atomic_load_n(&assisted,__ATOMIC_RELAXED),
                bytes,workerUsed?1u:0u,(unsigned long long)(elapsed/1000),indexed?1u:0u);
        }
    }
    return kIOReturnSuccess;
}

}
namespace patched {
static constexpr size_t kPhysicalPageBytes=4096;
static constexpr size_t kPhysicalBatchBytes=64*kPhysicalPageBytes;

static IOReturn maintainPhysicalRange(const NativeAdrenoPhysicalSpan *spans,size_t count,
    size_t position,size_t end,NativeAdrenoCacheOperation op,uint64_t &batches,bool indexed)
{
    size_t at=0;
    if(!indexed)
        while(at<count && position>=spans[at].offset+spans[at].bytes)++at;
    while(position<end) {
        // A fragmented IOSurface may have thousands of one-page spans.
        // Keep the same cache operations, but complete a bounded 64-page
        // batch across span boundaries, rather than one DSB pair per span.
        disable_preemption();uint64_t ctr;ctr=testCTR;
        const size_t line=(size_t)4<<((ctr>>16)&15);
        if(line>4096){enable_preemption();return kIOReturnUnsupported;}
        traceBarrier();
        const size_t remaining=end-position;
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
                if(!alias){traceBarrier();enable_preemption();return kIOReturnUnsupported;}
                maintainCacheRange(alias,alias+kPhysicalPageBytes,line,op);
            }
        }
        traceBarrier();enable_preemption();++batches;
    }
    return kIOReturnSuccess;
}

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
    __atomic_store_n(&parallelCacheCall,call,__ATOMIC_RELEASE);
    return true;
}

bool NativeAdrenoParallelCacheWorkerReady()
{
    return __atomic_load_n(&parallelCacheCall,__ATOMIC_ACQUIRE)!=nullptr;
}

static bool tryMaintainParallel(const NativeAdrenoPhysicalSpan *spans,size_t count,
    size_t offset,size_t bytes,NativeAdrenoCacheOperation op,uint64_t &batches,IOReturn &status,
    bool &workerUsed,bool indexed)
{
    const auto call=__atomic_load_n(&parallelCacheCall,__ATOMIC_ACQUIRE);
    if(!call || !IOLockTryLock(parallelCacheLock))return false;
    if(parallelCacheWork) {
        IOLockUnlock(parallelCacheLock);
        return false;
    }
    const size_t split=offset+((bytes/2)/kPhysicalBatchBytes)*kPhysicalBatchBytes;
    ParallelCacheWork work{spans,count,split,offset+bytes,op};
    work.indexed=indexed;
    // Complete preceding CPU writes before issuing CMO from another core.
    traceBarrier();
    parallelCacheWork=&work;
    (void)thread_call_enter(call);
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
    NativeAdrenoCacheOperation op,size_t preparedBytes,bool parallelDisjoint)
{
    if(!spans || !count || !bytes || ((offset|bytes|preparedBytes)&4095) || offset>SIZE_MAX-bytes ||
       op<NativeAdrenoClean || op>NativeAdrenoInvalidate)return kIOReturnBadArgument;
    if(preparedBytes && (offset>preparedBytes || bytes>preparedBytes-offset ||
       count>preparedBytes/kPhysicalPageBytes))return kIOReturnBadArgument;
    // Task import preparation already scoped a complete, pinned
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
    const bool attempted=parallelDisjoint && preparedBytes && bytes>=16u*1024u*1024u &&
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
            IOLog("mock cache worker: samples=%llu assisted=%llu bytes=%zu worker=%u elapsed_us=%llu indexed_v166=%u\n",
                (unsigned long long)sample,(unsigned long long)__atomic_load_n(&assisted,__ATOMIC_RELAXED),
                bytes,workerUsed?1u:0u,(unsigned long long)(elapsed/1000),indexed?1u:0u);
        }
    }
    return kIOReturnSuccess;
}

}
#include "/__THOR_ARCHIVE__/THOR_OUT/v217-unified/device/drivers/PongAdreno/submit/NativeAdrenoVmAlias.h"
class IOMemoryDescriptor;
struct NativeAdrenoTaskPages {
    IOMemoryDescriptor *descriptor=nullptr;
    NativeAdrenoPhysicalSpan *spans=nullptr;
    size_t bytes=0,span_count=0,span_capacity=0;
    bool read_only=false,prepared_cache=false,parallel_cache=false;
    uint32_t stage=0,persistent=0,fallback=0;
    uint64_t fail_pa=0,fail_offset=0;
};


#include <cstdio>
#include <random>
#include <chrono>
static unsigned orderAllocations=0;
static bool failAllocation=false;
#define IONewData(T,n) (++orderAllocations,failAllocation?nullptr:new T[n])
#define IODeleteData(p,T,n) delete[] p
static bool canMaintainImportInParallel(const NativeAdrenoTaskPages &pages,size_t aliasPages)
{
    if(pages.bytes<16u*1024u*1024u || aliasPages!=pages.bytes/4096 ||
        !pages.span_count || pages.span_count>UINT32_MAX)return false;
    // Sort only indices with the bounded-stack heap walk used by the GPU VM.
    // Check overlap before any compaction: duplicate PA must stay serial.
    auto *order=IONewData(uint32_t,pages.span_count);
    if(!order)return false;
    for(uint32_t i=0;i<pages.span_count;++i)order[i]=i;
    NativeAdrenoPhysicalIndex<NativeAdrenoPhysicalSpan>::sort(pages.spans,order,pages.span_count);
    bool disjoint=true;
    for(size_t i=1;i<pages.span_count;++i) {
        const auto &previous=pages.spans[order[i-1]];
        if(pages.spans[order[i]].physical<previous.physical+previous.bytes) {
            disjoint=false;
            break;
        }
    }
    IODeleteData(order,uint32_t,pages.span_count);
    return disjoint;
}
static bool importSpansDisjoint(const NativeAdrenoTaskPages &pages)
{
    // Sort only indices with the bounded-stack heap walk used by the GPU VM.
    // Check overlap before any compaction: duplicate PA must stay serial.
    auto *order=IONewData(uint32_t,pages.span_count);
    if(!order)return false;
    for(uint32_t i=0;i<pages.span_count;++i)order[i]=i;
    NativeAdrenoPhysicalIndex<NativeAdrenoPhysicalSpan>::sort(pages.spans,order,pages.span_count);
    bool disjoint=true;
    for(size_t i=1;i<pages.span_count;++i) {
        const auto &previous=pages.spans[order[i-1]];
        if(pages.spans[order[i]].physical<previous.physical+previous.bytes) {
            disjoint=false;
            break;
        }
    }
    IODeleteData(order,uint32_t,pages.span_count);
    return disjoint;
}

using patched::NativeAdrenoParallelCacheWorkerReady;
static void preparePlan(NativeAdrenoTaskPages &pages,size_t aliasPages){
    size_t bytes=pages.bytes;
    // Serial maintenance visits every alias in logical order, including repeats.
    // A physical overlap matters only if two CPU lanes can touch it concurrently.
    pages.prepared_cache=bytes>=16u*1024u*1024u && aliasPages==bytes/4096 &&
        pages.span_count && pages.span_count<=UINT32_MAX;
    pages.parallel_cache=pages.prepared_cache && NativeAdrenoParallelCacheWorkerReady() &&
        importSpansDisjoint(pages);
}


#include <thread>
#include <atomic>
#include <algorithm>
static volatile unsigned sink;
__attribute__((noinline)) static bool baseline(NativeAdrenoTaskPages &p,size_t aliases) {
    asm volatile("":::"memory");
    return canMaintainImportInParallel(p,aliases);
}
__attribute__((noinline)) static bool candidate(NativeAdrenoTaskPages &p,size_t aliases) {
    asm volatile("":::"memory");
    preparePlan(p,aliases);
    return p.prepared_cache;
}
int main(){
    using clock=std::chrono::steady_clock;
    constexpr size_t trials=151;
    unsigned order=0;
    for(size_t n:{4500u,4600u,16384u}){
        std::vector<uint64_t> pa(n);
        std::vector<NativeAdrenoPhysicalSpan> spans(n);
        for(size_t i=0;i<n;i++)pa[i]=0x100000+(i*3)*4096;
        std::mt19937 gen(218);
        std::shuffle(pa.begin(),pa.end(),gen);
        for(size_t i=0;i<n;i++)spans[i]={i*4096,pa[i],4096,pa[i]+0x100000000ull};
        NativeAdrenoTaskPages p{};
        p.spans=spans.data();p.span_count=n;p.bytes=n*4096;
        std::vector<double> old,now;
        auto bench=[&](bool b){
            const auto start=clock::now();
            bool ready=b?baseline(p,n):candidate(p,n);
            const auto stop=clock::now();
            assert(ready);
            sink+=ready;
            (b?old:now).push_back(std::chrono::duration<double,std::micro>(stop-start).count());
        };
        for(unsigned i=0;i<trials;++i){
           if(++order%2){bench(false);bench(true);}else{bench(true);bench(false);}
        }
        std::sort(old.begin(),old.end());std::sort(now.begin(),now.end());
        std::printf("%zu shuffled PFNs, classification median/p95 us: baseline %.3f/%.3f, candidate %.3f/%.3f; temporary allocation %zu -> 0 B\n",n,old[trials/2],old[trials*95/100],now[trials/2],now[trials*95/100],n*sizeof(uint32_t));
    }
}
