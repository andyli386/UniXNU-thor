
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

bool varyCTR=false;unsigned ctrReads=0;uint64_t readCTR(){if(!varyCTR)return testCTR;return uint64_t(4+(ctrReads++%2))<<16;}
using Ev=std::pair<int,uintptr_t>;std::vector<Ev> events;unsigned pinned=0;
void record(int kind,uintptr_t addr){assert(pinned);events.emplace_back(kind,addr);}
void disable_preemption(){assert(!pinned);++pinned;record(3,0);}
void enable_preemption(){assert(pinned==1);record(4,0);--pinned;}
namespace base {
template <NativeAdrenoCacheOperation Operation>
static inline void maintainCacheLines(uintptr_t address, uintptr_t end, size_t line)
{
#pragma clang loop unroll_count(4)
    for (; address < end; address += line) {
        if (Operation == NativeAdrenoClean) {
            record(0,address);
        } else if (Operation == NativeAdrenoCleanInvalidate) {
            record(1,address);
        } else {
            record(2,address);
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
        disable_preemption();uint64_t ctr;ctr=readCTR();
        const size_t line=(size_t)4<<((ctr>>16)&15);
        if(line>4096){enable_preemption();return kIOReturnUnsupported;}
        record(5,0);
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
                if(!alias){record(5,0);enable_preemption();return kIOReturnUnsupported;}
                maintainCacheRange(alias,alias+kPhysicalPageBytes,line,op);
            }
        }
        record(5,0);enable_preemption();++batches;
    }
    return kIOReturnSuccess;
}


}
namespace candidate {
template <NativeAdrenoCacheOperation Operation>
static inline void maintainCacheLine(uintptr_t address)
{
    if (Operation == NativeAdrenoClean) {
        record(0,address);
    } else if (Operation == NativeAdrenoCleanInvalidate) {
        record(1,address);
    } else {
        record(2,address);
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
        disable_preemption();uint64_t ctr;ctr=readCTR();
        const size_t line=(size_t)4<<((ctr>>16)&15);
        if(line>4096){enable_preemption();return kIOReturnUnsupported;}
        record(5,0);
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
                if(!alias){record(5,0);enable_preemption();return kIOReturnUnsupported;}
                maintainCacheRange(alias,alias+kPhysicalPageBytes,line,op);
            }
        }
        record(5,0);enable_preemption();++batches;
    }
    return kIOReturnSuccess;
}


}
int main() {
  std::vector<NativeAdrenoPhysicalSpan> spans;
  constexpr size_t n=4600;
  for(size_t i=0;i<n;++i){auto pa=(1+(i*3571)%n)*4096u;spans.push_back({i*4096,pa,4096,pa+0x10000000});}
  spans[45].aperture=spans[17].aperture;spans[45].physical=spans[17].physical;
  unsigned tests=0;
  auto run=[&](const auto &s,size_t a,size_t b,int exp,bool idx,NativeAdrenoCacheOperation op,int status) {
    testCTR=uint64_t(exp)<<16;
    std::vector<Ev> expected;events.clear();uint64_t batches0=0,batches1=0;
    auto r0=base::maintainPhysicalRange(s.data(),s.size(),a*4096,b*4096,op,batches0,idx);
    expected.swap(events);
    auto r1=candidate::maintainPhysicalRange(s.data(),s.size(),a*4096,b*4096,op,batches1,idx);
    assert(r0==status && r1==r0 && batches1==batches0 && events==expected && !pinned);++tests;
    if(!r1 && idx){
      size_t pos=0;
      for(size_t j=a;j<b;){
        size_t last=std::min(b,j+64);
        assert(events[pos++]==Ev(3,0));assert(events[pos++]==Ev(5,0));
        while(j<last){for(size_t off=0;off<4096;off+=size_t(4)<<exp)assert(events[pos++]==Ev(op,s[j].aperture+off));++j;}
        assert(events[pos++]==Ev(5,0));assert(events[pos++]==Ev(4,0));
      }
      assert(pos==events.size() && batches1==(b-a+63)/64);
    }
  };
  for(auto op:{NativeAdrenoClean,NativeAdrenoCleanInvalidate,NativeAdrenoInvalidate})
    for(int exp:{0,3,4,5,6,10,11,15})for(bool idx:{false,true})
      for(auto bounds:{std::pair<size_t,size_t>(0,0),{0,1},{21,85},{17,88},{4599,4600}})
        run(spans,bounds.first,bounds.second,exp,idx,op,bounds.second>bounds.first && exp>10?-1:0);
  for(size_t n:{4500u,4600u})run(spans,0,n,4,true,NativeAdrenoCleanInvalidate,0);
  spans[65].aperture=0;skipPage=spans[65].physical>>12;
  run(spans,0,128,4,false,NativeAdrenoCleanInvalidate,0);
  failPage=skipPage;skipPage=0;run(spans,0,128,4,false,NativeAdrenoCleanInvalidate,-1);
  std::vector<NativeAdrenoPhysicalSpan> merged{{0,4096,70*4096,0x20000000},{70*4096,0x400000,70*4096,0x30000000}};
  run(merged,67,135,4,false,NativeAdrenoCleanInvalidate,0);
  std::vector<NativeAdrenoPhysicalSpan> high{{0,4096,4096,UINTPTR_MAX-4095}};
  events.clear();uint64_t q=0;testCTR=4u<<16;
  assert(!base::maintainPhysicalRange(high.data(),1,0,4096,NativeAdrenoCleanInvalidate,q,true));
  auto old=events;assert(old.size()==4 && q==1);events.clear();q=0;
  assert(!candidate::maintainPhysicalRange(high.data(),1,0,4096,NativeAdrenoCleanInvalidate,q,true));
  assert(events==old && q==1);++tests;
  auto alternate=[&](auto fn){
    events.clear();q=0;ctrReads=0;varyCTR=true;
    assert(!fn(spans.data(),spans.size(),0,193*4096,NativeAdrenoCleanInvalidate,q,true));
    varyCTR=false;assert(ctrReads==4 && q==4);return events;
  };
  const auto a=alternate(base::maintainPhysicalRange);
  assert(a==alternate(candidate::maintainPhysicalRange));++tests;
  printf("%u exact old/new event and status comparisons passed; indexed ranges also matched a page/line/DSB oracle.\n",tests);
}
