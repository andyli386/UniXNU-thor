#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <functional>
#include <vector>
#include "PongScanoutWire.h"
using task_t = int*;
using IOReturn = int;
using wait_result_t = int;
enum { kIOReturnSuccess=0, kIOReturnBusy=1, kIOReturnNotReady, kIOReturnAborted,
       kIOReturnBadArgument, kIOReturnTimeout, kIOReturnNoMemory };
enum { kMillisecondScale, kIODirectionInOut, kIOMapAnywhere, THREAD_ABORTSAFE, THREAD_UNINT,
       THREAD_AWAKENED, THREAD_TIMED_OUT, GpuTraceDisplayFence, GpuTraceDisplay,
       GpuTraceDisplaySurface, GpuTraceDisplayLatch };
struct IOLock { bool held=false; } lock;
struct IOMemoryMap {
    void release() {} uint64_t getVirtualAddress() {return 4096;} size_t getLength(){return 4096;}
} mapping;
bool failMap=false;
struct IOMemoryDescriptor {
    IOMemoryMap* createMappingInTask(task_t,int,int){return failMap?nullptr:&mapping;}
    static IOMemoryDescriptor* withPhysicalAddress(uint64_t,size_t,int){return nullptr;}
    void retain(){} void release(){} IOReturn complete(){return 0;} IOReturn prepare(){return 0;}
    size_t getLength(){return 4096;}
} surface;
struct IOSubMemoryDescriptor {
    static IOMemoryDescriptor* withSubRange(IOMemoryDescriptor*s,size_t,size_t,int){return s;}
};
struct PE_Video {uint64_t v_baseAddr,v_width,v_height,v_rowBytes,v_depth,v_rotate,v_length,v_offset;};
int PE_current_console(PE_Video*){return 1;}
bool PE_parse_boot_argn(const char*,void*,size_t){return false;}
void IOLog(const char*,...){}
void gpuTraceEvent(int,...){}
extern "C" void pong_ramoops_diagnostic_write(const char*,int){}
void task_reference(task_t){} void task_deallocate(task_t){}
IOLock* IOLockAlloc(){return &lock;}
void IOLockLock(IOLock*l){assert(!l->held);l->held=true;}
void IOLockUnlock(IOLock*l){assert(l->held);l->held=false;}
void IOLockWakeup(IOLock*l,void*,bool){assert(l->held);}
uint64_t now=0;
std::vector<uint64_t> sleeps;
std::function<int(uint64_t)> schedule;
void clock_interval_to_deadline(unsigned n,int,uint64_t*d){*d=now+n;}
int IOLockSleepDeadline(IOLock*l,void*,uint64_t until,int){
    IOLockUnlock(l); sleeps.push_back(until); int rc=schedule(until); IOLockLock(l); return rc;
}
#include "late-fence/driver.inc"
int taskSlots[2]; constexpr task_t owner=taskSlots;
void reset(){
    assert(!lock.held); scanout_gate=&lock; client=0; workerReady=false; waiting=false; poisoned=false;
    idleNotify=false; pending={}; for(auto&s:sources)s={}; sequence=0; sourceUse=0; nextSource=1;
    now=0; sleeps.clear(); failMap=false; mode={2,1,16,16,64,4096};
#ifdef LATE
    awaitingLateCompletion=false;
#endif
    assert(pong_scanout_connect(owner)==0); workerReady=true;
}
PongScanoutFrame take(IOReturn expected=0) {
    PongScanoutWaitInfo w{500};PongScanoutFrame f{};
    assert(pong_scanout_call(owner,PongScanoutWait,&w,sizeof(w),&f,sizeof(f))==expected);
    return f;
}
IOReturn done(uint64_t seq,uint32_t status=0,task_t clientOwner=owner){
    PongScanoutDone d{seq,status,0};return pong_scanout_call(clientOwner,PongScanoutComplete,&d,sizeof(d),nullptr,0);
}
int submit(){return pong_scanout_frame(&surface,0,64,16,16);}
void noClaim(){
    reset();schedule=[](auto t){assert(t==8); now=t;return THREAD_TIMED_OUT;};
    assert(submit()==0 && now==8 && !pending.offered && !poisoned && !workerReady);
    assert(done(1)==kIOReturnBadArgument);
}
void spurious(){
    reset(); int n=0;schedule=[&](auto t){assert(t==8);if(++n==1){now=7;return THREAD_AWAKENED;}now=t;return THREAD_TIMED_OUT;};
    assert(submit()==0 && n==2 && now==8 && !pending.offered);
}
void atBoundary(uint32_t status){
    reset();uint64_t id=0;
    schedule=[&](auto t){
        if(!id){assert(t==8);now=t;auto f=take();id=f.sequence;assert(id && f.source_id && f.address && f.bytes==4096);return THREAD_TIMED_OUT;}
        assert(t==2000 && pending.delivered);now=100;assert(done(id,status)==0);return THREAD_AWAKENED;};
    if(status==0)assert(submit()==1 && !poisoned && workerReady && !pending.offered);
    else if(status==PongScanoutNotSubmitted)assert(submit()==0 && !poisoned && !workerReady && !pending.offered);
    else assert(submit()==2 && poisoned && pending.delivered);
}
void quick(){
    reset();schedule=[](auto t){assert(t==8);now=1;auto f=take();assert(done(f.sequence)==0);return THREAD_AWAKENED;};
    assert(submit()==1 && sleeps.size()==1 && now==1);
}
void mapFailure(){
    reset();failMap=true;schedule=[](auto){take(kIOReturnNoMemory);return THREAD_AWAKENED;};
    assert(submit()==0 && !pending.offered && !poisoned && !workerReady);
}
void disconnectBeforeClaim(){
    reset();schedule=[](auto){pong_scanout_disconnect(owner);return THREAD_AWAKENED;};
    assert(submit()==0 && !pending.offered && !poisoned && !client);
}
uint64_t overdue(){
    reset();uint64_t id=0;
    schedule=[&](auto t){now=t;if(!id){assert(t==8);id=take().sequence;}else assert(t==2000);return THREAD_TIMED_OUT;};
    assert(submit()==2 && poisoned && pending.delivered && !pending.done && now==2000);
    assert(submit()==2);return id;
}
#ifdef LATE
void late(uint32_t status){
    auto id=overdue();
    assert(done(id+1)==kIOReturnBadArgument && poisoned);
    assert(done(id,0,owner+1)==kIOReturnNotReady && poisoned);
    assert(done(id,status)==0);
    if(status && status!=PongScanoutNotSubmitted){
        assert(poisoned && pending.delivered && pending.done);
        assert(done(id)==kIOReturnNotReady && poisoned);
    } else {
        assert(!poisoned && !pending.offered);
        assert(done(id)==kIOReturnBadArgument);
        if(!status){
            schedule=[&](auto){auto next=take();assert(next.sequence>id);assert(done(next.sequence)==0);return THREAD_AWAKENED;};
            assert(submit()==1);
        } else {assert(!workerReady);}
    }
}
void closedOrphan(){
    auto id=overdue();pong_scanout_disconnect(owner);
    assert(done(id)==kIOReturnNotReady && poisoned);
    assert(pong_scanout_connect(owner+1)==kIOReturnBusy);
}
#endif
int main(){
    noClaim();spurious();atBoundary(0);atBoundary(PongScanoutNotSubmitted);atBoundary(99);
    quick();mapFailure();disconnectBeforeClaim();overdue();
    puts("9 handoff/retirement scenarios passed");
#ifdef LATE
    late(0);late(PongScanoutNotSubmitted);late(99);closedOrphan();
    puts("4 additional late completion scenarios passed");
#endif
}
