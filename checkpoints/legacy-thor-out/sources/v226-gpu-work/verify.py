"""Execute the shipped and patched Objective-C ownership collectors on the Mac's native ARM64."""
from pathlib import Path
import subprocess,json
w=Path(__file__).resolve().parent
fixture=r'''#import <Foundation/Foundation.h>
@protocol MTLBuffer @end
#include <cassert>
#include <algorithm>
#include <atomic>
#include <map>
#include <set>
#include <vector>
#include <string>
#include <dlfcn.h>
#define NBLOG(...) ((void)0)
struct S {uintptr_t base;size_t bytes,planes;};

static void *IOSurfaceGetBaseAddress(S *s){return (void*)s->base;}
static size_t IOSurfaceGetAllocSize(S *s){return s->bytes;}
static size_t IOSurfaceGetPlaneCount(S *s){return s->planes;}
@interface NBBuffer:NSObject
@property void *wrapped;
@property NSUInteger length;
@end
@implementation NBBuffer
@end
@interface NBTexture:NSObject
@property (nonatomic,strong) NBBuffer *buffer;
@property (nonatomic,strong) NBTexture *parent;
@property S *surface;
@DECL@
@end
@implementation NBTexture
@synthesize buffer=_buffer;
@GETTER@
@INTERNAL@
@end
using R=std::pair<uint64_t,uint64_t>;using V=std::vector<R>;
static std::string gLoaderPath="test";static V requests[3], vaFlush;
static std::map<R,int> results;static bool fail;static unsigned callCount;
static void sys_dcache_flush(void *a,size_t b){vaFlush.emplace_back((uintptr_t)a,b);}
static uint64_t nowUs(){return 0;}
static uint64_t gSurfaceFlushDuplicates,gSurfaceFlushBytes;
static struct {void add(uint64_t){}} gTimeSurfaceFlush;
static void *mockOpen(const char *,int){return (void*)1;}
static int mockClose(void*){return 0;}
static int32_t one(uint64_t a,uint64_t n,uint32_t phase){requests[phase].emplace_back(a,n);return 0;}
static int32_t batch(const uint64_t *p,uint32_t n,uint32_t phase,uint64_t *mask){
 ++callCount;if(fail)return 17;
 for(unsigned i=0;i<n;i++){R r={p[i*2],p[i*2+1]};requests[phase].push_back(r);if(results[r])*mask|=1ULL<<i;}
 return 0;
}
static void *mockSym(void*,const char *n){return strstr(n,"batch")?(void*)batch:(void*)one;}
#define dlopen mockOpen
#define dlsym mockSym
#define dlclose mockClose
@COLLECT@
static NBBuffer *buf(uint64_t a,uint64_t n){NBBuffer *b=[NBBuffer new];b.wrapped=(void*)a;b.length=n;return b;}
static NBTexture *tex(NBBuffer *b,S *s){NBTexture *t=[NBTexture new];t.buffer=b;t.surface=s;return t;}
int main(){@autoreleasepool {
 constexpr bool patched=@FIX@;
 S padded{0x1000000,18841600,0},packed{0x4000000,18432000,1},multi{0x8000000,1253376,2};
 NBBuffer *b=buf(padded.base,padded.bytes),*k=buf(packed.base,packed.bytes),*v=buf(multi.base,multi.bytes);
 NBTexture *a=tex(b,&padded),*view=tex(b,&padded),*other=tex(k,&packed),*planes=tex(v,&multi),*owned=tex(buf(0,65536),nullptr);view.parent=a;
 NBBuffer *logical=buf(0x10000000,4100);NBTexture *plain=tex(logical,nullptr);
 assert(a.buffer==nil && other.buffer==nil && view.buffer==nil && planes.buffer==nil && plain.buffer==logical);
 NSMutableSet *surfaces=[NSMutableSet setWithArray:@[a,view,other,planes]];
 NSMutableSet *owners=[NSMutableSet setWithArray:@[a,view,plain,logical,owned]];
 std::set<R> want={{0x10000000,8192}};
 if(patched){want.insert({padded.base,padded.bytes});want.insert({packed.base,packed.bytes});@MULTI@}
 for(auto phase:{2,1}) {
  requests[phase].clear();vaFlush.clear();results.clear();for(auto r:want)results[r]=1;
  HostRanges confirmed;assert(syncActiveImports(surfaces,owners,phase,confirmed));
  assert(std::set<R>(requests[phase].begin(),requests[phase].end())==want && requests[phase].size()==want.size());
  assert(std::set<R>(confirmed.begin(),confirmed.end())==want);
  flushSurfaces(surfaces,confirmed);
  assert(vaFlush.size()==(patched?@PATCHFLUSH@:3));if(!patched)assert(gSurfaceFlushBytes>=padded.bytes);
 }
 vaFlush.clear();results.clear();HostRanges covered;
 assert(syncActiveImports(surfaces,owners,2,covered)&&covered.empty());flushSurfaces(surfaces,covered);assert(vaFlush.size()==3);
 fail=true;SyncFailure err;assert(!syncActiveImports(surfaces,owners,2,covered,&err)&&err.status==17);
 fail=false;NSMutableSet *many=[NSMutableSet set];for(int i=0;i<69;i++)[many addObject:buf(0x10000000+8192*i,4096)];
 callCount=0;requests[1].clear();assert(syncActiveImports([NSMutableSet set],many,1,covered));assert(callCount==2 && requests[1].size()==69);
 printf("ARM64 %s: public API, command publish and completion acquire, full padded/imported extent, reused view, plain buffer, empty coverage fallback, error, batch boundary PASS\n",patched?"candidate":"v225 control");
}}
'''
for mode in ('control','candidate'):
    s=(w/mode/'NativeBridgeMetalFrontend.mm').read_text()
    get=next(x for x in s.splitlines() if x.startswith('- (id<MTLBuffer>)buffer {return _surface?'))
    internal=next((x for x in s.splitlines() if x.startswith('- (NBBuffer *)hostSyncBacking {')),'')
    decl='- (NBBuffer *)hostSyncBacking;' if internal else ''
    collect=s[s.index('using HostRanges='):s.index('static NBTexture *textureOnBuffer(')]
    for phase,data in [('1','_surfaces,_resourceOwners,1,kernelSynced,&syncFailure'),('2','_surfaces,_resourceOwners,2,kernelSynced')]:
        assert 'syncActiveImports('+data+')' in s
    candidate='true' if internal else 'false'
    t=fixture.replace('@DECL@',decl).replace('@GETTER@',get).replace('@INTERNAL@',internal).replace('@COLLECT@',collect).replace('@FIX@',candidate)
    limited='IOSurfaceGetPlaneCount' in internal
    t=t.replace('@MULTI@','' if limited else 'want.insert({multi.base,multi.bytes});').replace('@PATCHFLUSH@','1' if limited else '0')
    f=w/mode/'verify-host.mm';f.write_text(t);exe=f.with_suffix('')
    subprocess.run(['xcrun','clang++','-std=c++17','-fobjc-arc','-fsanitize=address,undefined','-framework','Foundation',str(f),'-o',str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
