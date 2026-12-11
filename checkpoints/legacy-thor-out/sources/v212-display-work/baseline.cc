#include <algorithm>
#include <array>
#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <thread>
#include <unordered_map>
#include <vector>
#include <cstdint>
using UInt32=uint32_t;
using IOOptionBits=uint32_t;
using IOReturn=int;
enum { kIOReturnSuccess=0,kIOReturnNotFound=1,kIOReturnNoMemory=2,kIOReturnBadArgument=3,kIOReturnNoResources=4,kIOReturnNotReady=5,kIOReturnBusy=6 };
enum {kIOMapAnywhere=1,kIOMapInhibitCache=2,kIODirectionInOut=3,kIOMemoryTypePhysical64=4};
uint32_t native_adreno_view_diag[7]{};
struct {unsigned forced_unmaps=0;} native_adreno_metal_diag;
struct {std::mutex lock_object;std::mutex* lock=&lock_object;} g;
void IOLockLock(std::mutex*m){m->lock();}
void IOLockUnlock(std::mutex*m){m->unlock();}
bool failTable=false,failRanges=false,failDescriptor=false;
#define IONewZero(type,count) (failTable?nullptr:new type[count]())
#define IONewData(type,count) (failRanges?nullptr:new type[count])
#define IODeleteData(ptr,type,count) delete[] ptr
struct IOAddressRange {uint64_t addr,len;};
struct IOMemoryDescriptor {
    static inline std::atomic<int> alive=0;
    std::atomic<int> refs{1};
    IOMemoryDescriptor(){++alive;}
    ~IOMemoryDescriptor(){--alive;}
    void retain(){assert(refs.fetch_add(1)>0);}
    void release(){int n=refs.fetch_sub(1);assert(n>0);if(n==1)delete this;}
    static IOMemoryDescriptor*withAddressRanges(IOAddressRange*r,UInt32 n,IOOptionBits,void*){assert(r && n);return failDescriptor?nullptr:new IOMemoryDescriptor;}
};
struct NativeAdrenoMemory {
    struct Span{uint64_t physical=4096,bytes=4096;};
    bool sys=true;IOMemoryDescriptor *md=nullptr;size_t count=1;Span span;
    bool system()const{return sys;} IOMemoryDescriptor* descriptor(){return md;}
    size_t spanCount()const{return count;}const Span*spans()const{return &span;}
};
struct Core {
    std::vector<NativeAdrenoMemory> mem=std::vector<NativeAdrenoMemory>(16385);
    std::vector<bool> valid=std::vector<bool>(16385);
    NativeAdrenoMemory*memoryForToken(uint32_t t){return t<valid.size() && valid[t]?&mem[t]:nullptr;}
    void create(uint32_t t,bool sys=true){assert(!valid[t]);valid[t]=true;mem[t].sys=sys;mem[t].md=sys?new IOMemoryDescriptor:nullptr;}
    void destroy(uint32_t t){assert(valid[t]);valid[t]=false;if(mem[t].md)mem[t].md->release();}
    ~Core(){for(unsigned t=1;t<valid.size();t++)if(valid[t])destroy(t);}
};
struct IOMemoryMap {
    bool fail=false,block=false,entered=false,resume=false,released=false;
    std::mutex m;std::condition_variable cv;
    IOReturn unmap(){std::unique_lock<std::mutex> l(m);entered=true;cv.notify_all();if(block)cv.wait(l,[this]{return resume;});return fail?kIOReturnNoResources:0;}
    void release(){assert(!released);released=true;}
};
struct AGXDeviceUserClient {
    static constexpr size_t MaxViews=16384;
    struct View {uint32_t token;IOMemoryDescriptor *descriptor;};
    View*views_=nullptr;
    bool closing_=false,live_=true;
    Core core; Core*core_=&core;
    std::unordered_map<IOMemoryDescriptor*,std::vector<IOMemoryMap*>> mappings;
    std::mutex mappingLock;
    IOMemoryMap*removeMappingForDescriptor(IOMemoryDescriptor*p){
        std::lock_guard<std::mutex> l(mappingLock);
        auto it=mappings.find(p);
        if(it==mappings.end()||it->second.empty())return nullptr;
        auto *m=it->second.back();it->second.pop_back();return m;
    }
    void attach(IOMemoryDescriptor*md,IOMemoryMap*m){std::lock_guard<std::mutex> l(mappingLock);mappings[md].push_back(m);}
    IOReturn dropViews(uint32_t token);
    IOReturn clientMemoryForType(UInt32 type,IOOptionBits *options,IOMemoryDescriptor **memory);
    ~AGXDeviceUserClient(){assert(dropViews(0)==0);delete[] views_;}
};
IOReturn AGXDeviceUserClient::dropViews(uint32_t token)
{
    for(;;) {
        IOMemoryDescriptor *view=nullptr;
        uint32_t viewToken=0;
        IOLockLock(g.lock);
        if(views_)for(size_t i=0;i<MaxViews;++i) {View &v=views_[i];if(v.descriptor && (!token || v.token==token)) {view=v.descriptor;viewToken=v.token;v.descriptor=nullptr;v.token=0;break;}}
        IOLockUnlock(g.lock);
        if(!view)return kIOReturnSuccess;
        /* OSPtr is a raw retained pointer in this archive (shared pointers
         * are not enabled). The old boolean loop leaked that reference and
         * never unmapped its PTEs. Explicitly revoke before freeing BO pages,
         * including client death with maps still owned by an IOKit port. */
        while(IOMemoryMap *mapping=removeMappingForDescriptor(view)) {
            const IOReturn status=mapping->unmap();
            mapping->release();
            if(status) {
                // Keep the backing object alive on an actual VM failure.
                IOLockLock(g.lock);
                if(views_)for(size_t i=0;i<MaxViews;++i)if(!views_[i].descriptor) {
                    views_[i]={viewToken,view};view=nullptr;break;
                }
                IOLockUnlock(g.lock);
                return status;
            }
            native_adreno_metal_diag.forced_unmaps=native_adreno_metal_diag.forced_unmaps+1;
        }
        view->release();
    }
}
IOReturn AGXDeviceUserClient::clientMemoryForType(UInt32 type,IOOptionBits *options,IOMemoryDescriptor **memory)
{
    if(memory)*memory=nullptr;
    if(!memory || !options)return kIOReturnBadArgument;
    IOReturn status=kIOReturnNotFound;
    native_adreno_view_diag[0]=native_adreno_view_diag[0]+1;
    /* [5]: threads inside this function right now (a thread stuck here, on the gate or in a mapping, shows as a non-zero count that stays). */
    struct Inside {Inside() {__atomic_fetch_add(&native_adreno_view_diag[5],1,__ATOMIC_RELAXED);} ~Inside() {__atomic_fetch_sub(&native_adreno_view_diag[5],1,__ATOMIC_RELAXED);}} inside;
    IOLockLock(g.lock);
    if(closing_) {IOLockUnlock(g.lock);return kIOReturnNotReady;}
    if(!views_)views_=IONewZero(View,MaxViews);
    if(!views_) {IOLockUnlock(g.lock);return kIOReturnNoMemory;}
    for(size_t i=0;i<MaxViews;++i)if(views_[i].descriptor && views_[i].token==type) {
        views_[i].descriptor->retain();*memory=views_[i].descriptor;
        NativeAdrenoMemory *bo=live_?core_->memoryForToken(type):nullptr;
        *options=kIOMapAnywhere|((bo && bo->system())?0:kIOMapInhibitCache);
        native_adreno_view_diag[2]=native_adreno_view_diag[2]+1;
        IOLockUnlock(g.lock);
        return kIOReturnSuccess;
    }
    NativeAdrenoMemory *backing=live_?core_->memoryForToken(type):nullptr;
    if(backing && backing->system() && backing->descriptor()) {
        // Map the VM object whose prepare() owns the pages/cache attribute,
        // rather than creating a second physical pager over a wired UPL.
        for(size_t i=0;i<MaxViews;++i)if(!views_[i].descriptor) {
            IOMemoryDescriptor *descriptor=backing->descriptor();
            descriptor->retain();views_[i]={type,descriptor};
            descriptor->retain();*memory=descriptor;*options=kIOMapAnywhere;
            status=kIOReturnSuccess;native_adreno_view_diag[1]++;break;
        }
    } else if(backing) {
        /* The BO's pages are cached in the kernel and the GPU's PTEs are non-cacheable, so the client needs an uncached
         * view. A mapping of the buffer descriptor with a different cache mode is not reliable, so describe the same raw
         * physical spans (the ones the SMMU maps) and ask for kIOMapInhibitCache, exactly how the board code maps the
         * ring and the GMU windows. The descriptor does not retain the pages: the client must unmap before BoCpuUnmap/BoFree. */
        /* A BO's pages can come scattered, one span per page (a 64 MiB BO is 16384 of them): the descriptor takes them all, as many as the GPU's
         * own table accepts. A fixed 64-entry array made every scattered BO above 256 KiB fail to map (VK_ERROR_MEMORY_MAP_FAILED, int-084),
         * only when memory happened to be fragmented. The descriptor copies the ranges. */
        enum {MaxSpans=65536};
        const size_t count=backing->spanCount();
        if(!count || count>MaxSpans)status=kIOReturnNoResources;
        else {
            IOAddressRange *ranges=IONewData(IOAddressRange,count);
            if(!ranges)status=kIOReturnNoMemory;
            else {
                for(size_t i=0;i<count;++i)ranges[i]={backing->spans()[i].physical,backing->spans()[i].bytes};
                IOMemoryDescriptor *descriptor=IOMemoryDescriptor::withAddressRanges(ranges,(UInt32)count,
                    static_cast<IOOptionBits>(kIODirectionInOut)|static_cast<IOOptionBits>(kIOMemoryTypePhysical64),nullptr);
                IODeleteData(ranges,IOAddressRange,count);
                if(!descriptor)status=kIOReturnNoMemory;
                else {
                    bool cached=false;
                    for(size_t i=0;i<MaxViews;++i)if(!views_[i].descriptor) {views_[i].token=type;views_[i].descriptor=descriptor;descriptor->retain();cached=true;break;}
                    if(!cached) {
                        /* Never hand out a view that cannot be torn down again. */
                        descriptor->release();
                        status=kIOReturnNoResources;
                    } else {
                        *memory=descriptor;
                        *options=kIOMapAnywhere|kIOMapInhibitCache;
                        native_adreno_view_diag[1]=native_adreno_view_diag[1]+1;
                        status=kIOReturnSuccess;
                    }
                }
            }
        }
    }
    IOLockUnlock(g.lock);
    if(status){native_adreno_view_diag[3]=native_adreno_view_diag[3]+1;native_adreno_view_diag[4]=(uint32_t)status;}
    return status;
}
static IOReturn get(AGXDeviceUserClient& c,uint32_t t,IOMemoryDescriptor **md,IOOptionBits *flags=nullptr) {
    IOOptionBits local=0;return c.clientMemoryForType(t,flags?flags:&local,md);
}
static void basics(){
    AGXDeviceUserClient c;
    IOMemoryDescriptor *x,*y; IOOptionBits a;
    assert(c.clientMemoryForType(1,nullptr,&x)==kIOReturnBadArgument && x==nullptr);
    for(uint32_t t:{0u,16385u,UINT32_MAX,140u})assert(get(c,t,&x)==kIOReturnNotFound && !x);
    assert(!c.dropViews(UINT32_MAX) && !c.dropViews(0));
    for(uint32_t t:{1u,128u,8192u,16384u}) {
        c.core.create(t);auto*original=c.core.mem[t].md;
        assert(!get(c,t,&x,&a) && x==original && a==kIOMapAnywhere && x->refs==3);
        assert(!get(c,t,&y,&a)&& y==x && x->refs==4);x->release();y->release();
        IOMemoryMap m1,m2;c.attach(original,&m1);c.attach(original,&m2);
        assert(!c.dropViews(t) && m1.released && m2.released && original->refs==1);
        assert(!c.dropViews(t));c.core.destroy(t);
        c.core.create(t,false);assert(!get(c,t,&x,&a)&&a==(kIOMapAnywhere|kIOMapInhibitCache)&&x->refs==2);
        assert(!get(c,t,&y,&a)&&y==x);x->release();y->release();assert(!c.dropViews(t));c.core.destroy(t);
    }
    c.core.create(3,false);c.core.mem[3].count=65537;
    assert(get(c,3,&x)==kIOReturnNoResources && !x);
    c.core.mem[3].count=1;failRanges=true;assert(get(c,3,&x)==kIOReturnNoMemory && !x);failRanges=false;
    failDescriptor=true;assert(get(c,3,&x)==kIOReturnNoMemory && !x);failDescriptor=false;
    AGXDeviceUserClient b;b.core.create(9);failTable=true;assert(get(b,9,&x)==kIOReturnNoMemory && !x);failTable=false;
    b.closing_=true;assert(get(b,9,&x)==kIOReturnNotReady && !x);
}
static void failure(){
    AGXDeviceUserClient c;c.core.create(127);
    IOMemoryDescriptor* original;assert(!get(c,127,&original));original->release();
    IOMemoryMap fail;fail.fail=true;c.attach(original,&fail);
    assert(c.dropViews(127)==kIOReturnNoResources && fail.released && original->refs==2);
    IOMemoryDescriptor* again;assert(!get(c,127,&again)&&again==original);again->release();
    // A mapping retained by IOUserClient is still visited on a later pass.
    IOMemoryMap other;c.attach(original,&other);assert(!c.dropViews(127) && other.released && original->refs==1);
}
#if CANDIDATE
static void race(){
    AGXDeviceUserClient c,other;c.core.create(77);c.core.create(2);other.core.create(77);
    IOMemoryDescriptor *first;assert(!get(c,77,&first));first->release();IOMemoryMap m;m.block=true;c.attach(first,&m);
    std::thread a([&]{assert(!c.dropViews(77));});
    {std::unique_lock<std::mutex> lock(m.m);m.cv.wait(lock,[&]{return m.entered;});}
    IOMemoryDescriptor *p;assert(get(c,77,&p)==kIOReturnBusy && !p);assert(c.dropViews(77)==kIOReturnBusy);
    assert(!get(c,2,&p));p->release();
    assert(!get(other,77,&p) && p!=first);p->release();
    assert(c.dropViews(0)==kIOReturnBusy);
    {std::lock_guard<std::mutex> lock(m.m);m.resume=true;}m.cv.notify_all();a.join();
    assert(first->refs==1);assert(!c.dropViews(0));c.core.destroy(77);c.core.create(77);
    assert(!get(c,77,&p)&&p==c.core.mem[77].md);p->release();assert(!c.dropViews(77));
}
#endif
static void full(){
    AGXDeviceUserClient c;IOMemoryDescriptor* md;
    for(unsigned t=1;t<=16384;t++){c.core.create(t);assert(!get(c,t,&md));md->release();}
    for(unsigned t=1;t<=16384;t+=2){assert(!c.dropViews(t));assert(c.core.mem[t].md->refs==1);}
    assert(!c.dropViews(0));for(unsigned t=1;t<=16384;t++)assert(c.core.mem[t].md->refs==1);
}
static void benchmark(unsigned n){
    AGXDeviceUserClient c;
    for(unsigned i=1;i<=n;++i)c.core.create(i);
    auto now=[] {return std::chrono::steady_clock::now();};
    auto elapsed=[](auto a,auto b){return std::chrono::duration<double,std::micro>(b-a).count();};
    auto start=now();
    for(unsigned i=1;i<=n;++i){IOMemoryDescriptor* p;assert(!get(c,i,&p));p->release();}
    auto created=now();unsigned repeat=4;
    for(unsigned r=0;r<repeat;r++)for(unsigned i=n;i>0;i--){IOMemoryDescriptor* p;assert(!get(c,i,&p));p->release();}
    auto hit=now();assert(!c.dropViews(0));auto closed=now();
    printf("%u %.3f %.3f %.3f\n",n,elapsed(start,created),elapsed(created,hit)/(n*repeat),elapsed(hit,closed));
}
int main(int argc,char**) {
    if(argc>1){for(unsigned round=0;round<7;round++)for(unsigned n:{128u,512u,2048u,8192u})benchmark(n);return 0;}
    basics();failure();
    #if CANDIDATE
    for(unsigned i=0;i<32;i++)race();
    #endif
    full();assert(IOMemoryDescriptor::alive==0);puts("mapping boundary, descriptor references, failure preservation, slot reuse, full capacity and teardown passed");
}
