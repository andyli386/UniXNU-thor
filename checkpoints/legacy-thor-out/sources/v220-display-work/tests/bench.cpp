
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <random>
#include <numeric>
using IOReturn=int;using vm_offset_t=uintptr_t;using ppnum_t=uint64_t;
constexpr int kIOReturnSuccess=0,kIOReturnUnsupported=-1;
enum NativeAdrenoCacheOperation {NativeAdrenoClean,NativeAdrenoCleanInvalidate,NativeAdrenoInvalidate};
struct NativeAdrenoPhysicalSpan {uint64_t offset,physical,bytes;uintptr_t aperture;};
volatile uint64_t testCTR=4ul<<16;
uint64_t skipPage=0,failPage=0;
bool pmap_valid_page(ppnum_t page){return page!=skipPage;}
uintptr_t phystokv(uint64_t p){return (p>>12)==failPage?0:p+0x10000000;}
void disable_preemption(){asm volatile("":::"memory");} void enable_preemption(){asm volatile("":::"memory");}
namespace base {
template <NativeAdrenoCacheOperation Operation>
static inline void maintainCacheLines(uintptr_t address, uintptr_t end, size_t line)
{
#pragma clang loop unroll_count(4)
    for (; address < end; address += line) {
        if (Operation == NativeAdrenoClean) {
            __asm__ volatile("dc cvac, %0" :: "r"(address) : "memory");
        } else if (Operation == NativeAdrenoCleanInvalidate) {
            __asm__ volatile("dc civac, %0" :: "r"(address) : "memory");
        } else {
            __asm__ volatile("dc ivac, %0" :: "r"(address) : "memory");
        }
    }
}

static inline void maintainCacheRange(uintptr_t address, uintptr_t end, size_t line,
    NativeAdrenoCacheOperation operation)
{
    switch (operation) {
    case NativeAdrenoClean:
        maintainCacheLines<NativeAdrenoClean>(address, end, line);
        break;
    case NativeAdrenoCleanInvalidate:
        maintainCacheLines<NativeAdrenoCleanInvalidate>(address, end, line);
        break;
    case NativeAdrenoInvalidate:
        maintainCacheLines<NativeAdrenoInvalidate>(address, end, line);
        break;
    }
}

static constexpr size_t kPhysicalPageBytes=4096;
static constexpr size_t kPhysicalBatchBytes=64*kPhysicalPageBytes;

__attribute__((noinline)) IOReturn maintainPhysicalRange(const NativeAdrenoPhysicalSpan *spans,size_t count,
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
        __asm__ volatile("dsb sy":::"memory");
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
                if(!alias){__asm__ volatile("dsb sy":::"memory");enable_preemption();return kIOReturnUnsupported;}
                maintainCacheRange(alias,alias+kPhysicalPageBytes,line,op);
            }
        }
        __asm__ volatile("dsb sy":::"memory");enable_preemption();++batches;
    }
    return kIOReturnSuccess;
}


}
namespace candidate {
template <NativeAdrenoCacheOperation Operation>
static inline void maintainCacheLine(uintptr_t address)
{
    if (Operation == NativeAdrenoClean) {
        __asm__ volatile("dc cvac, %0" :: "r"(address) : "memory");
    } else if (Operation == NativeAdrenoCleanInvalidate) {
        __asm__ volatile("dc civac, %0" :: "r"(address) : "memory");
    } else {
        __asm__ volatile("dc ivac, %0" :: "r"(address) : "memory");
    }
}

template <NativeAdrenoCacheOperation Operation>
static inline void maintainCacheLines(uintptr_t address, uintptr_t end, size_t line)
{
#pragma clang loop unroll_count(4)
    for (; address < end; address += line) {
        maintainCacheLine<Operation>(address);
    }
}

static inline void maintainCacheRange(uintptr_t address, uintptr_t end, size_t line,
    NativeAdrenoCacheOperation operation)
{
    switch (operation) {
    case NativeAdrenoClean:
        maintainCacheLines<NativeAdrenoClean>(address, end, line);
        break;
    case NativeAdrenoCleanInvalidate:
        maintainCacheLines<NativeAdrenoCleanInvalidate>(address, end, line);
        break;
    case NativeAdrenoInvalidate:
        maintainCacheLines<NativeAdrenoInvalidate>(address, end, line);
        break;
    }
}

static constexpr size_t kPhysicalPageBytes=4096;
static constexpr size_t kPhysicalBatchBytes=64*kPhysicalPageBytes;

__attribute__((noinline)) IOReturn maintainPhysicalRange(const NativeAdrenoPhysicalSpan *spans,size_t count,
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
        __asm__ volatile("dsb sy":::"memory");
        const size_t remaining=end-position;
        const size_t limit=position+(remaining<kPhysicalBatchBytes?remaining:kPhysicalBatchBytes);
        if(indexed && line==64 && op==NativeAdrenoCleanInvalidate) {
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
        __asm__ volatile("dsb sy":::"memory");enable_preemption();++batches;
    }
    return kIOReturnSuccess;
}


}
#include <pthread.h>
int main(){
  assert(pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE,0)==0);
  using clock=std::chrono::steady_clock;
  static volatile uint64_t sink;
  constexpr size_t maxPages=4600*4;
  void *mem=nullptr;assert(posix_memalign(&mem,4096,4096*maxPages)==0);
  std::vector<size_t> order(maxPages);std::iota(order.begin(),order.end(),0);
  std::mt19937 rng(220);std::shuffle(order.begin(),order.end(),rng);
  std::vector<NativeAdrenoPhysicalSpan> spans;
  for(size_t i=0;i<maxPages;++i)spans.push_back({i*4096,order[i]*4096,4096,uintptr_t(mem)+order[i]*4096});
  for(size_t count:{4500u,4600u,18200u})for(bool dirty:{false,true}){
    std::vector<double> v[2];
    for(size_t k=0;k<130;k++){
      unsigned side=(k/2+k%2)%2;
      if(dirty || k<2) memset(mem,0x37,maxPages*4096);
      asm volatile(""::"r"(mem):"memory");
      uint64_t batches=0; auto start=clock::now();
      auto fn=side?candidate::maintainPhysicalRange:base::maintainPhysicalRange;
      int status=0; size_t wanted=0,at=0;
      for(size_t n:count==18200?std::vector<size_t>{4500,4600,4500,4600}:std::vector<size_t>{count}){
        status|=fn(spans.data()+at,n,0,n*4096,NativeAdrenoCleanInvalidate,batches,true);wanted+=(n+63)/64;at+=n;
      }
      auto done=clock::now();assert(status==0 && batches==wanted);sink+=batches;
      if(k>=8)v[side].push_back(std::chrono::duration<double,std::micro>(done-start).count());
    }
    for(auto &a:v) std::sort(a.begin(),a.end());
    printf("%zu pages, %s pass, median/p95 us baseline %.2f/%.2f candidate %.2f/%.2f\n",count,dirty?"dirty":"clean",v[0][30],v[0][57],v[1][30],v[1][57]);fflush(stdout);
  }
  free(mem);
}
