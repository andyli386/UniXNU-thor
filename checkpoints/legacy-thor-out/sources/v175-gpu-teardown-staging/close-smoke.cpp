#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using IOReturn=int;
static constexpr int kIOReturnSuccess=0;
static constexpr int kIOReturnNotReady=1;
static constexpr int kIOReturnTimeout=2;
static constexpr unsigned NativeAdrenoMaxClients=8;
static bool held=false, healthy=true;
static uint64_t ticks=0;
static unsigned idleCount=0;
static std::vector<std::string> logs;
static void IOLockLock(void *) { assert(!held); held=true; }
static void IOLockUnlock(void *) { assert(held); held=false; }
static void IOLog(const char *format,...)
{
    assert(!held);
    char buffer[256];
    va_list args;
    va_start(args,format);
    vsnprintf(buffer,sizeof buffer,format,args);
    va_end(args);
    logs.emplace_back(buffer);
}
static void IOSleep(int) { assert(!held); ++idleCount; ticks+=100000; }
static void pong_scanout_disconnect(void *) {}
static bool pong_adreno_native_healthy() { return healthy; }
struct Clock { void *cookie; uint64_t (*now_us)(void *); bool (*idle)(void *); };
struct Submit {
    unsigned timeoutCount=0;
    int waitAll(Clock *,int timeout) {
        assert(held && timeout==0);
        if(timeoutCount) {--timeoutCount; return kIOReturnTimeout;}
        return kIOReturnSuccess;
    }
};
struct Core {
    int status=0;
    unsigned releases=0;
    uint64_t windowPeak() { return 1ull<<20; }
    int releaseAll(Clock *,int timeout) {
        assert(held && timeout==0);
        ticks+=90;
        ++releases;
        return status;
    }
};
struct NativeAdrenoClientRecord { unsigned closes=0, slot=0, peak_mib=0; };
static NativeAdrenoClientRecord *clientRecord(const char*) {return nullptr;}
struct { unsigned closes=0; } native_adreno_metal_diag;
class AGXDeviceUserClient {
public:
    char name_[20]="Preferences";
    unsigned slot_=2;
    bool closing_=false, live_=true, handoffOnly_=false, kernel_=false;
    void *handoffTask_=nullptr;
    Core own;
    Core *core_=&own;
    int unmapStatus=0;
    unsigned terminations=0;
    IOReturn clientClose();
    IOReturn dropViews(int token) { assert(!held && closing_ && !token); ticks+=70; return unmapStatus; }
    void terminate() { assert(!held); ++terminations; }
    void release() { assert(!held); }
};
static AGXDeviceUserClient *gMailboxOwner=nullptr;
static Submit submit;
static struct {
   void *lock=nullptr;
   Clock clock{nullptr, [](void *) { return ++ticks; }, nullptr};
   bool kernel_client=true, slots[8]={};
   Submit *submit=&::submit;
   unsigned closed=0;
} g;

#include "close-exact.inc"

int main()
{
    AGXDeviceUserClient quiet;
    assert(quiet.clientClose()==0 && logs.empty() && quiet.terminations==1);

    gBoTiming=true;
    AGXDeviceUserClient good;
    submit.timeoutCount=1;
    assert(good.clientClose()==0 && good.own.releases==1 && good.terminations==1 && !good.live_ && idleCount==1);
    assert(logs.size()==3 && logs[0].find("id=1 phase=begin")!=std::string::npos);
    assert(logs[1].find("id=1 phase=views status=0x0")!=std::string::npos);
    assert(logs[2].find("id=1 phase=end drain_status=0x0 status=0x0")!=std::string::npos);
    assert(logs[2].find("release_attempted=1 release_us=91")!=std::string::npos);

    AGXDeviceUserClient unmap;
    unmap.unmapStatus=3;
    assert(unmap.clientClose()==3 && unmap.own.releases==0 && unmap.terminations==0);
    assert(logs.size()==5 && logs[4].find("id=2 phase=views status=0x3")!=std::string::npos);

    AGXDeviceUserClient unhealthy;
    healthy=false;
    assert(unhealthy.clientClose()==1 && unhealthy.own.releases==0 && unhealthy.live_);
    assert(logs.size()==8 && logs[7].find("drain_status=0x1 status=0x1")!=std::string::npos);
    assert(logs[7].find("release_attempted=0")!=std::string::npos);

    healthy=true;
    AGXDeviceUserClient timeout;
    submit.timeoutCount=10;
    assert(timeout.clientClose()==2 && timeout.own.releases==0 && timeout.live_);
    assert(logs.size()==11 && logs[10].find("drain_status=0x2 status=0x2")!=std::string::npos);

    AGXDeviceUserClient vmFailure;
    submit.timeoutCount=0;
    vmFailure.own.status=4;
    assert(vmFailure.clientClose()==4 && vmFailure.own.releases==1 && vmFailure.live_ && vmFailure.terminations==0);
    assert(logs.size()==14 && logs[13].find("drain_status=0x0 status=0x4")!=std::string::npos);

    for(unsigned i=0;i<35;++i) { AGXDeviceUserClient more; assert(more.clientClose()==0); }
    assert(logs.size()==14+(32-5)*3);
    puts("PASS exact GPU close body: no logging under gate, success, unmap failure, global health/timeout, release failure, memlog, 32-close cap");
}
