#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <mutex>
#include <vector>
#define PONG_GUEST_22H374 1
using thread_call_param_t=void *;using IOReturn=unsigned;
static constexpr unsigned kIOReturnNoMemory=1,kIOReturnAborted=2,kIOReturnSuccess=0;
static constexpr uint64_t NSEC_PER_MSEC=1000000;
static constexpr unsigned kMillisecondScale=NSEC_PER_MSEC;
static constexpr unsigned page_size=4096;
static std::atomic<uint64_t> now{NSEC_PER_MSEC},touch{},fillDue{},reclaimDue{};
static uint32_t vm_page_free_count=1000000,vm_page_free_target=1000;
static std::atomic<unsigned> made{},destroyed{},accepted{},cancelled{};
static int during;static bool healthy=true;
static bool gBoTiming=false;
struct Pages { unsigned id{};};
using NativeAdrenoSystemPages=Pages;
struct {void *prewarm_call=(void*)1,*spare_reclaim=(void*)2;Pages *prepared_spares[4]{};bool prewarm_pending=false,demand_spare=true;std::mutex lock;std::mutex *spare_lock=&lock;unsigned quiet_deferrals=0;uint64_t spare_published_at=0;} g;
extern "C" uint64_t pong_touch_last_event_time() __attribute__((weak_import));
#ifndef NO_TOUCH
extern "C" uint64_t pong_touch_last_event_time(){return touch.load();}
#endif
static void IOSimpleLockLock(std::mutex*p){p->lock();}
static void IOSimpleLockUnlock(std::mutex*p){p->unlock();}
static void clock_interval_to_deadline(unsigned ms,unsigned scale,uint64_t *to){*to=now.load()+uint64_t(ms)*scale;}
static void absolutetime_to_nanoseconds(uint64_t diff,uint64_t *n){*n=diff;}
static uint64_t mach_absolute_time(){return now.load();}
static void thread_call_enter1_delayed(void*c,void*,uint64_t d){assert(c);(c==g.prewarm_call?fillDue:reclaimDue).store(d);}
static void thread_call_enter(void*c){assert(c==g.prewarm_call);fillDue=now.load();}
static bool pong_adreno_native_healthy(){return healthy;}
struct BoTiming {static bool take(unsigned&,unsigned){return false;} static uint64_t now(){return ::now;}};
#define IONew(T,n) new T
#define IODelete(p,T,n) delete p
template<typename...Args>static void IOLog(Args...){}
static void reportRenderSpareRequest(bool,IOReturn){}
struct NativeAdrenoMemory{
 static IOReturn prepareSystem(size_t n,Pages*p){assert(n==64u*1024*1024);p->id=++made;return 0;}
 static IOReturn prepareSystem(size_t n,Pages*p,bool(*run)()){
    assert(run());
    const auto ret=prepareSystem(n,p);
    if(during==1)touch=now.load();
    if(during==2)__atomic_store_n(&vm_page_free_count,1000u,__ATOMIC_RELAXED);
    return run()?ret:kIOReturnAborted;
 }
 static void discardSystem(Pages*p){if(p->id){++destroyed;p->id=0;}}
};
#include "spare.inc"
static void fill(){auto d=fillDue.exchange(0);assert(d);now=d;prepareRenderSpare(nullptr,nullptr);}
static void cleanup(){auto d=reclaimDue.exchange(0);assert(d);now=d;reclaimDemandSpare(nullptr,nullptr);}
static unsigned slots(){unsigned n=0;for(auto& e:g.prepared_spares)n+=__atomic_load_n(&e,__ATOMIC_ACQUIRE)!=nullptr;return n;}
int main(){
 assert(!g.prewarm_pending && !fillDue && !slots());
#ifdef NO_TOUCH
 scheduleRenderSpare(0);fill();fill();fill();
 assert(!slots()&&!fillDue&&!g.prewarm_pending);
 puts("PASS unknown touch source leaves mode 2 idle and falls back to normal allocation");return 0;
#else
 scheduleRenderSpare(0);assert(fillDue==now+3*1000*NSEC_PER_MSEC);fill();
 assert(slots()==1 && reclaimDue && !fillDue && !g.prewarm_pending);
 auto born=g.spare_published_at;cleanup();assert(reclaimDue && slots()==1);
 now=born+16u*60u*1000u*NSEC_PER_MSEC;reclaimDemandSpare(nullptr,nullptr);
 assert(slots()==0 && !fillDue);cleanup();
 touch=now.load();scheduleRenderSpare(0);
 for(unsigned i=0;i<3;i++){touch=fillDue-1;fill();}
 assert(!slots() && !fillDue&&!g.prewarm_pending);
 auto count=made.load();vm_page_free_count=vm_page_free_target;touch=0;
 scheduleRenderSpare(0);fill();assert(!slots()&&!fillDue&&made==count);
 vm_page_free_count=1000000;
 for(int i=1;i<=2;i++){touch=0;during=i;scheduleRenderSpare(0);fill();assert(!slots()&&!fillDue);vm_page_free_count=1000000;}
 during=0;touch=0;scheduleRenderSpare(0);fill();assert(slots()==1);
 vm_page_free_count=vm_page_free_target;cleanup();assert(!slots()&&!fillDue);
 vm_page_free_count=1000000;
 // Simultaneous consumer and pressure reclaim must have a single owner.
 for(unsigned cycle=0;cycle<120;cycle++) {
    scheduleRenderSpare(0);fill();assert(slots()==1);
    vm_page_free_count=vm_page_free_target;
    std::atomic<bool> go{false};std::vector<std::thread> threads;
    for(unsigned j=0;j<6;j++)threads.emplace_back([&]{while(!go.load()){}Pages p;if(takeRenderSpare(p)){assert(p.id);accepted++;}});
    std::thread pressure([&]{while(!go.load()){};reclaimDemandSpare(nullptr,nullptr);});
    go=true;for(auto &t:threads)t.join();pressure.join();assert(!slots());
    vm_page_free_count=1000000;
 }
 assert(made==destroyed+accepted);
 fillDue=0;g.prewarm_pending=false;g.demand_spare=false;
 scheduleRenderSpare(2000);fill();fill();fill();fill();assert(slots()==4 && !fillDue);
 for(auto&e:g.prepared_spares){NativeAdrenoMemory::discardSystem(e);delete e;e=nullptr;}
 assert(made==destroyed+accepted);
 puts("PASS fresh page ownership; cold/idle trigger; three bounded wakeups; pressure and age reclamation; new input/pressure mid-prepare; 120 six-consumer and reclaim races; original four-slot behavior");
#endif
}
