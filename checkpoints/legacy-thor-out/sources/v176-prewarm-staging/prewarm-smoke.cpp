#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>

#define PONG_GUEST_22H374 1
extern "C" uint64_t pong_touch_last_event_time(void) __attribute__((weak_import));
static uint64_t lastTouch, now=1, due;
static unsigned immediate, delayed, prepares, receipts;
#ifndef NO_TOUCH
extern "C" uint64_t pong_touch_last_event_time(void) {return lastTouch;}
#endif

using thread_call_param_t=void *;
using IOReturn=unsigned;
static constexpr IOReturn kIOReturnNoMemory=1;
static constexpr uint64_t NSEC_PER_MSEC=1000000;
static constexpr unsigned kMillisecondScale=NSEC_PER_MSEC;
static constexpr unsigned page_size=16384;
static unsigned vm_page_free_count=100000, vm_page_free_target=1024;
static bool healthy=true, gBoTiming=true;
static bool allocated=true;
struct NativeAdrenoSystemPages {};
static struct {void *prewarm_call=reinterpret_cast<void *>(1);NativeAdrenoSystemPages *prepared_spares[4]={};bool prewarm_pending=false;} g;
struct NativeAdrenoMemory {
    static IOReturn prepareSystem(size_t n, NativeAdrenoSystemPages *) {assert(n==64*1024*1024);++prepares;return allocated?0:1;}
    static void discardSystem(NativeAdrenoSystemPages *) {}
};
#define IONew(T,n) new T
#define IODelete(obj,T,n) delete obj
static bool pong_adreno_native_healthy(){return healthy;}
static uint64_t mach_absolute_time(){return now;}
static void absolutetime_to_nanoseconds(uint64_t dt,uint64_t *n){*n=dt;}
static void clock_interval_to_deadline(unsigned ms,unsigned scale,uint64_t *to){*to=now+uint64_t(ms)*scale;}
static void thread_call_enter1_delayed(void *c,void *,uint64_t when){assert(c && !due && when>now);++delayed;due=when;}
static void thread_call_enter(void *c){assert(c && !due);++immediate;due=now;}
struct BoTiming {
    static bool take(unsigned &i,unsigned max){return i++<max;}
    static uint64_t now(){return ::now;}
};
template<typename... Args> static void IOLog(const char *,Args...){++receipts;}

#include "prewarm-exact.inc"

static void worker() {assert(due && g.prewarm_pending);now=due;due=0;prepareRenderSpare(nullptr,nullptr);}
static void takeSpare(){assert(g.prepared_spares[0]);delete g.prepared_spares[0];g.prepared_spares[0]=nullptr;}
int main()
{
    scheduleRenderSpare(2000);
    assert(due==now+2000*NSEC_PER_MSEC && delayed==1 && !immediate);
    worker();
    assert(prepares==1 && g.prepared_spares[0] && immediate==1);
    worker(); worker(); worker();
    assert(prepares==4 && !g.prewarm_pending && !due);
    scheduleRenderSpare(0);
    assert(!due);
    takeSpare();
    lastTouch=now;
#ifdef NO_TOUCH
    assert(!renderSpareTouchActive());
    scheduleRenderSpare(0);
    worker();
    assert(prepares==5 && !g.prewarm_pending && !due);
    puts("PASS missing weak touch source preserves existing behavior");
#else
    assert(renderSpareTouchActive());
    ++lastTouch;
    assert(renderSpareTouchActive());
    scheduleRenderSpare(0);
    worker();
    const uint64_t firstRetry=due;
    assert(g.prewarm_pending && due==now+500*NSEC_PER_MSEC && prepares==4 && delayed==2);
    scheduleRenderSpare(0);
    assert(due==firstRetry && delayed==2);
    lastTouch=firstRetry-10*NSEC_PER_MSEC;
    worker();
    assert(g.prewarm_pending && due==now+500*NSEC_PER_MSEC && prepares==4 && delayed==3);
    worker();
    assert(prepares==5 && !g.prewarm_pending && !due && g.prepared_spares[0]);
    takeSpare();
    vm_page_free_count=vm_page_free_target;
    scheduleRenderSpare(0); worker();
    assert(prepares==5 && !g.prewarm_pending && !due);
    vm_page_free_count=100000;
    healthy=false;
    scheduleRenderSpare(0); worker();
    assert(prepares==5 && !g.prewarm_pending && !due);
    healthy=true; allocated=false;
    scheduleRenderSpare(0); worker();
    assert(prepares==6 && !g.prewarm_pending && !due && !g.prepared_spares[0]);
    allocated=true;
    scheduleRenderSpare(0); worker();
    assert(prepares==7 && !g.prewarm_pending && !due && g.prepared_spares[0]);
    puts("PASS startup zero sentinel, future timestamp, repeated touch deferral, pending coalescing, four-slot fill, unpressured fallback, health and failed allocation");
#endif
    for (auto *p:g.prepared_spares)delete p;
}
