#import <Foundation/Foundation.h>
#include <stdint.h>
#include <algorithm>
#include <vector>
#include <utility>
#include <random>
#include <cassert>
using HostRanges=std::vector<std::pair<uint64_t,uint64_t>>;
struct Range {uintptr_t base;size_t bytes;};
using TestSurfaceRef = Range*;
static void *IOSurfaceGetBaseAddress(TestSurfaceRef s) { return (void*)(s->base); }
static size_t IOSurfaceGetAllocSize(TestSurfaceRef s) { return s->bytes; }
@interface NBTexture:NSObject
@property(nonatomic,assign) TestSurfaceRef surface;
@end
@implementation NBTexture
@end
static uint64_t nowUs() {return 0;}
static uint64_t gSurfaceFlushBytes,gSurfaceFlushDuplicates;
struct Time { void add(uint64_t) {} }; static Time gTimeSurfaceFlush;
static HostRanges result;
static void sys_dcache_flush(void* p,size_t n) {assert(n);result.emplace_back((uintptr_t)p,n);}
#include "flush-body.inc"

static HostRanges invoke(HostRanges in,HostRanges confirmed) {
  @autoreleasepool {
    auto *set=[NSMutableSet new];
    std::vector<Range> backing; backing.reserve(in.size());
    for(auto pair:in) {
      backing.push_back({pair.first,pair.second});
      NBTexture *t=[NBTexture new]; t.surface=&backing.back(); [set addObject:t];
    }
    result.clear(); gSurfaceFlushBytes=0;flushSurfaces(set,confirmed);
    uint64_t sum=0;for(auto r:result)sum+=r.second;assert(sum==gSurfaceFlushBytes);
    return result;
  }
}
static void expect(HostRanges in,HostRanges synced,HostRanges wanted) {
  assert(invoke(in,synced)==wanted);
}
int main() {
  // Page-size units here model exact kernel replies. Inputs may begin/end mid-page.
  expect({{100,20},{120,20}},{{110,20}},{{100,10},{130,10}});
  expect({{100,20},{120,20}},{{100,40}},{});
  expect({{100,10},{120,20}},{{100,40}},{});
  expect({{100,20},{120,20}},{{100,10},{110,10}},{{120,20}});
  expect({{0,40},{UINT64_MAX-1,3},{1,0},{30,12}},{{0,40},{UINT64_MAX-1,3},{1,0}},{{30,12}});
  expect({{UINT64_MAX-9,9}},{{UINT64_MAX-7,4}},{{UINT64_MAX-9,2},{UINT64_MAX-3,3}});
  // Same VA, different command/phase: no previous coverage can survive this call.
  expect({{100,40}},{{100,40}},{});expect({{100,40}},{},{{100,40}});
  // Two adjacent full-screen extents seen on this board, one is confirmed in this fixture.
  constexpr size_t packed=18432000,padded=18841600;
  expect({{4096,packed},{4096+packed,padded}},{{4096,packed}},{{4096+packed,padded}});
  std::mt19937 rng(1283918);
  for (int test=0;test<15000;++test) {
    unsigned n1=rng()%14,n2=rng()%14;
    HostRanges in,synced;
    bool src[128]{},ok[128]{},seen[128]{};
    for(unsigned i=0;i<n1+n2;++i){
      unsigned at=1+rng()%124,len=rng()%(128-at);
      (i<n1?in:synced).push_back({at,len});
      for(unsigned j=at;j<at+len;++j)(i<n1?src:ok)[j]=true;
    }
    auto out=invoke(in,synced);
    for(auto r:out)for(unsigned j=r.first;j<r.first+r.second;++j){assert(j<128&&!seen[j]);seen[j]=true;}
    for(unsigned j=1;j<128;++j)assert(seen[j]==(src[j]&&!ok[j]));
  }
  puts("PASS 15000 randomized phase-local cases and overflow, fallback, alias, fragment, cross-phase & real-size synthetic cases.");
}
