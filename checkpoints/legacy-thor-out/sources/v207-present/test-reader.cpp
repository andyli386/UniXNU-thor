
#include <cassert>
#include <cstdint>
#include <cstring>
#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <mutex>
#include <thread>
#include <vector>
#include "photo.inc"
#define IOLog(...) ((void)0)
#define NSEC_PER_USEC 1000
enum {THREAD_AWAKENED, THREAD_TIMED_OUT, THREAD_UNINT, kGpuPoisonDisplayRetry};
using wait_result_t=int;
struct MiniIOSurface {
    uint32_t gpuWriters=0, displayReaders=0, drawn=0, sid=1;
    bool gpuFailed=false;
    uint64_t lastGpuWriterRelease=0;
    struct {uint32_t pixelFormat=0;} info;
};
bool logGpuPoisonRetry(MiniIOSurface*,int,unsigned&){return false;}
bool logGpuSurfaceReceipt(){return false;}
static std::mutex lock;
static std::condition_variable cv;
static bool sleeping=false;
static std::mutex *gSurfaceLock=&lock;
void IOLockLock(std::mutex *m){m->lock();}
void IOLockUnlock(std::mutex *m){m->unlock();}
void IOLockWakeup(std::mutex*,void*,bool){cv.notify_all();}
uint64_t mach_absolute_time(){return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();}
void absolutetime_to_nanoseconds(uint64_t t,uint64_t*out){*out=t;}
int IOLockSleepDeadline(std::mutex*m,void*,uint64_t d,int){
    std::unique_lock<std::mutex> l(*m,std::adopt_lock);
    sleeping=true;cv.notify_all();
    auto until=std::chrono::steady_clock::time_point(std::chrono::nanoseconds(d));
    auto status=cv.wait_until(l,until);
    l.release();return status==std::cv_status::timeout?THREAD_TIMED_OUT:THREAD_AWAKENED;
}
enum class MiniIOSurfaceWriterState : uint8_t {
	None = 0,
	Immediate,
	Released,
	Unattributed,
	TimedOut,
	Poisoned,
	NotReady,
};
struct MiniIOSurfaceReadTiming {
	uint64_t lockTicks;
	uint64_t writerTicks;
	uint64_t resumeTicks;
	bool waitedForWriter;
	/* Optional base-layer observations, in absolute Mach ticks. Zero is
	 * unavailable. Release is the IOSurface ownership handoff receipt. */
	uint64_t baseWriterLocked;
	uint64_t baseWriterRelease;
	uint64_t baseWriterResumed;
	uint32_t baseWritersAtLock;
	MiniIOSurfaceWriterState baseWriterState;
};
bool
MiniIOSurfaceDrawn(MiniIOSurface *surface, uint64_t deadline, uint32_t swapID,
    MiniIOSurfaceReadTiming *timing, bool traceBaseWriter)
{
	if (surface == NULL) {
		return false;
	}
	const uint64_t began = mach_absolute_time();
	wait_result_t waitResult = THREAD_AWAKENED;
	IOLockLock(gSurfaceLock);
	const uint64_t locked = timing ? mach_absolute_time() : 0;
	const bool waitedForWriter = timing && surface->gpuWriters && !surface->gpuFailed;
	const uint32_t writersAtLock = timing && traceBaseWriter ? surface->gpuWriters : 0;
	while (surface->gpuWriters && !surface->gpuFailed && waitResult == THREAD_AWAKENED) {
		/* Only the dedicated presenter enters here. The absolute deadline
		 * bounds the wait, independent of transient thread aborts. */
		waitResult = IOLockSleepDeadline(gSurfaceLock, surface, deadline, THREAD_UNINT);
	}
	const bool ready = !surface->gpuWriters && !surface->gpuFailed && !surface->drawn;
	if (ready) {
		surface->displayReaders++;
	}
	if (timing && (ready || traceBaseWriter)) {
		const uint64_t resumed = waitedForWriter ? mach_absolute_time() : 0;
		const uint64_t released = ready && waitedForWriter ? surface->lastGpuWriterRelease : 0;
		/* The final writer publishes release under this lock before waking
		 * readers. Reject stamps outside the observed wait. */
		const bool observedRelease = released && released >= locked && released <= resumed;
		if (ready) {
			timing->lockTicks += locked - began;
			if (waitedForWriter) {
				timing->waitedForWriter = true;
				if (observedRelease) {
					timing->writerTicks += released - locked;
					timing->resumeTicks += resumed - released;
				} else {
					timing->writerTicks += resumed - locked;
				}
			}
		}
		if (traceBaseWriter) {
			timing->baseWriterLocked = locked;
			timing->baseWriterRelease = observedRelease ? released : 0;
			timing->baseWriterResumed = resumed;
			timing->baseWritersAtLock = writersAtLock;
			if (surface->gpuFailed) {
				timing->baseWriterState = MiniIOSurfaceWriterState::Poisoned;
			} else if (!ready && waitResult == THREAD_TIMED_OUT) {
				timing->baseWriterState = MiniIOSurfaceWriterState::TimedOut;
			} else if (!ready) {
				timing->baseWriterState = MiniIOSurfaceWriterState::NotReady;
			} else if (!waitedForWriter) {
				timing->baseWriterState = MiniIOSurfaceWriterState::Immediate;
			} else {
				timing->baseWriterState = observedRelease ? MiniIOSurfaceWriterState::Released :
				    MiniIOSurfaceWriterState::Unattributed;
			}
		}
	}
	static unsigned poisonDisplayRetryReceipts;
	const bool poison = surface->gpuFailed, drawn = surface->drawn;
	const bool logFailure = !ready && (poison ?
	    logGpuPoisonRetry(surface, kGpuPoisonDisplayRetry, poisonDisplayRetryReceipts) :
	    logGpuSurfaceReceipt());
	const uint32_t writers = surface->gpuWriters, readers = surface->displayReaders;
	IOLockUnlock(gSurfaceLock);
	if (logFailure) {
		uint64_t nanos;
		absolutetime_to_nanoseconds(mach_absolute_time() - began, &nanos);
		IOLog("PONG IOSURFACE: swap=%u sid=%u format=%#x writers=%u readers=%u poison=%d drawn=%d wait=%d elapsed_us=%llu\n",
		    swapID, surface->sid, surface->info.pixelFormat, writers, readers, poison, drawn,
		    waitResult, nanos / NSEC_PER_USEC);
	}
	return ready;
}
void MiniIOSurfaceDisplayDone(MiniIOSurface *surface)
{
    IOLockLock(gSurfaceLock);
    if(surface->displayReaders)--surface->displayReaders;
    IOLockWakeup(gSurfaceLock,surface,false);IOLockUnlock(gSurfaceLock);
}


int main(){
    std::vector<uint32_t> src(256*(5888/4)),dst(256*1440);
    const auto* a=reinterpret_cast<const uint8_t*>(src.data());
    const auto* b=reinterpret_cast<const uint8_t*>(dst.data());
    for(unsigned run=0;run<60;++run){
        MiniIOSurface surface;surface.gpuWriters=2;
        MiniIOSurfaceReadTiming timing{};
        std::fill(src.begin(),src.end(),0);std::fill(dst.begin(),dst.end(),0);
        bool sampled=false,allowRelease=false; sleeping=false;
        bool poison=(run%3==1),timeout=(run%3==2);
        std::thread reader([&]{
            if(!MiniIOSurfaceDrawn(&surface,mach_absolute_time()+(timeout?20000000ull:2000000000ull),1,&timing,true))return;
            ThorPhotosTopSample sample;
            sample.observe(a,5888,nullptr,0);
            for(unsigned y=0;y<256;y++)for(unsigned x=0;x<1440;x++)dst[y*1440+x]=src[y*(5888/4)+x]|0xff000000u;
            sample.observe(a,5888,b,5760);
            assert(sample.changed==0 && sample.mismatch==0 && sample.before[0]==0x616263);
            {
                std::unique_lock<std::mutex> guard(lock);
                sampled=true;cv.notify_all();
                cv.wait(guard,[&]{return allowRelease;});
            }
            MiniIOSurfaceDisplayDone(&surface);
        });
        {
            std::unique_lock<std::mutex> guard(lock);
            cv.wait(guard,[&]{return sleeping;});
            assert(!surface.displayReaders && !sampled);
            --surface.gpuWriters;cv.notify_all();
        }
        if(!timeout){
            std::lock_guard<std::mutex> guard(lock);
            assert(!surface.displayReaders && !sampled);
            std::fill(src.begin(),src.end(),0x616263);
            surface.gpuFailed=poison;
            --surface.gpuWriters;surface.lastGpuWriterRelease=mach_absolute_time();cv.notify_all();
        }
        if(!timeout&&!poison){
            std::unique_lock<std::mutex> guard(lock);cv.wait(guard,[&]{return sampled;});
            assert(surface.displayReaders==1 && surface.gpuWriters==0);
            allowRelease=true;cv.notify_all();
        }
        reader.join();assert(surface.displayReaders==0);assert(sampled==(!timeout&&!poison));
        if(timeout)assert(timing.baseWriterState==MiniIOSurfaceWriterState::TimedOut);
        if(poison)assert(timing.baseWriterState==MiniIOSurfaceWriterState::Poisoned);
    }
    std::puts("PASS: 60 ARM64 two-writer vs presenter thread interleavings; source sample only after final release, two-point readback within display reader, none after poison/timeout");
}
