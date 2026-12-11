#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
using IOReturn=int;using IOOptionBits=unsigned;using IOByteCount=size_t;using addr64_t=uint64_t;
enum {kIOReturnSuccess=0,kIOReturnBadArgument=1,kIOReturnNoMemory=2,kIOReturnUnsupported=3,kIOReturnAborted=4,kIODirectionInOut=1,kIOMemoryMapperNone=2,kIOMemoryPageable=4,kIOMapWriteCombineCache=8,NativeAdrenoCleanInvalidate};
static constexpr size_t large=64u<<20;
static unsigned live,wired,checks,stopAt,cacheRuns,wcRuns;static int fail;
struct IOBufferMemoryDescriptor{
 bool prepared=false;size_t length;
 static IOBufferMemoryDescriptor*inTaskWithOptions(void*,int options,size_t bytes,size_t page){assert(options==15&&page==4096);if(fail==1)return nullptr;++live;return new IOBufferMemoryDescriptor{false,bytes};}
 int prepare(){assert(!prepared);if(fail==2)return kIOReturnNoMemory;prepared=true;++wired;return 0;}
 size_t getLength(){return length-(fail==3);}
 uint64_t getPhysicalSegment(size_t off,size_t*len,int){assert(prepared&&off<length);*len=4096;return fail==4&&off==8192?0:0x10000000ull+off*2;}
 int complete(){assert(prepared);prepared=false;--wired;return 0;}void release(){assert(!prepared&&live);--live;delete this;}
};
struct NativeAdrenoPhysicalSpan{size_t offset;uint64_t physical;size_t bytes;};
struct NativeAdrenoSystemPages{IOBufferMemoryDescriptor*descriptor{};size_t bytes{};NativeAdrenoPhysicalSpan*spans{};size_t span_count{},span_capacity{};};
struct NativeAdrenoMemory{
 static int prepareSystem(size_t,NativeAdrenoSystemPages*);
 static int prepareSystem(size_t,NativeAdrenoSystemPages*,bool(*)());
 static void discardSystem(NativeAdrenoSystemPages*);
};
#define IONewData(T,n) new T[n]
#define IODeleteData(p,T,n) delete[] p
static uint64_t mach_absolute_time(){static uint64_t n;return ++n;}
static void absolutetime_to_nanoseconds(uint64_t d,uint64_t*p){*p=d;}
template<typename...Args> static void IOLog(Args...){}
static IOReturn NativeAdrenoMaintainPhysicalSpans(const NativeAdrenoPhysicalSpan*span,size_t n,size_t offset,size_t bytes,int op){
 assert(n==64&&offset==0&&bytes==n*4096&&op==NativeAdrenoCleanInvalidate);
 for(size_t i=0;i<n;i++)assert(span[i].bytes==4096&&span[i].offset==i*4096);++cacheRuns;
 return fail==5&&cacheRuns==2?kIOReturnUnsupported:0;
}
static IOReturn NativeAdrenoReassertWriteCombined(const NativeAdrenoPhysicalSpan*,size_t n,uint32_t*){assert(n==64);++wcRuns;return fail==6&&wcRuns==2?kIOReturnUnsupported:0;}
#include "memory.inc"
static bool keep(){return ++checks!=stopAt;}
int main(){
 for(stopAt=1;stopAt<=257;stopAt++){
  NativeAdrenoSystemPages pages;cacheRuns=wcRuns=checks=0;
  assert(NativeAdrenoMemory::prepareSystem(large,&pages,keep)==kIOReturnAborted);
  assert(live==0&&wired==0&&checks==stopAt&&!pages.descriptor&&!pages.spans);
  assert(cacheRuns==(stopAt<=2?0:stopAt-2)&&wcRuns==cacheRuns);
 }
 stopAt=0;
 for(fail=1;fail<=6;fail++){
    NativeAdrenoSystemPages pages;cacheRuns=wcRuns=checks=0;
    assert(NativeAdrenoMemory::prepareSystem(large,&pages,keep)!=0);
    assert(!pages.descriptor&&live==0&&wired==0);
 }
 fail=0;
 for(int i=0;i<2;i++){
  NativeAdrenoSystemPages pages;cacheRuns=wcRuns=checks=0;
  const int result=i?NativeAdrenoMemory::prepareSystem(large,&pages):NativeAdrenoMemory::prepareSystem(large,&pages,keep);
  assert(result==0&&live==1&&wired==1&&pages.bytes==large&&pages.span_count==large/4096);
  assert(cacheRuns==256&&wcRuns==256&&checks==(i?0:257));
  for(size_t k=0;k<pages.span_count;k++)assert(pages.spans[k].offset==k*4096&&pages.spans[k].physical==0x10000000ull+k*8192&&pages.spans[k].bytes==4096);
  NativeAdrenoMemory::discardSystem(&pages);assert(!pages.descriptor&&!pages.spans&&live==0&&wired==0);
 }
 puts("PASS actual prepareSystem/discardSystem with mixed successful/error descriptors, 257 cancellation positions and exact 16,384 validated physical spans; direct and background successful results identical");
}
