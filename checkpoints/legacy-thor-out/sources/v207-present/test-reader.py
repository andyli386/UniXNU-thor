from pathlib import Path
import subprocess
out=Path(__file__).resolve().parent
base=out.parent/'v206-optimized/build-tree/.cache/xnu-work/iokit/Kernel'
s=(base/'MiniIOSurface.cpp').read_text()
h=(base/'MiniIOSurface.h').read_text()
t=r'''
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
'''
t+=h[h.index('enum class MiniIOSurfaceWriterState'):h.index('/* Acquires a display reader')]
t+=s[s.index('bool\nMiniIOSurfaceDrawn('):s.index('extern "C" void\nnative_pong_ui_services_start')]
t+=r'''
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
'''
(out/'test-reader.cpp').write_text(t)
subprocess.run(['clang++','-std=c++17','-arch','arm64','-O1','-fsanitize=address,undefined',str(out/'test-reader.cpp'),'-o',str(out/'test-reader')],check=True)
subprocess.run([str(out/'test-reader')],check=True)
