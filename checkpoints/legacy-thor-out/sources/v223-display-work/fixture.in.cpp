#include <atomic>
#include <mutex>
#include <condition_variable>
#include <thread>
#include <future>
#include <cassert>
#include <cstdint>
#include <cstdio>
using IOReturn=int;
enum {kIOReturnSuccess, kIOReturnBusy,kIOReturnNotReady,kIOReturnBadArgument, failure };
constexpr unsigned big=18432000;
int native_adreno_trace_stage=0,native_adreno_import_live[1]{};
static thread_local bool locked=false;
static std::mutex lock;
static std::condition_variable changed;
static struct Global {std::mutex *lock=&::lock;} g;
void IOLockLock(std::mutex *l){assert(!locked);l->lock();locked=true;}
void IOLockUnlock(std::mutex *l){assert(locked);locked=false;l->unlock();}
void IOLockWakeup(std::mutex *,bool *,bool){assert(locked);changed.notify_all();}
static std::atomic<int> closeSleeps=0;
enum {THREAD_UNINT};
void IOLockSleep(std::mutex *l,bool *,int){
    assert(locked);++closeSleeps;std::unique_lock<std::mutex> guard(*l,std::adopt_lock);
    changed.wait(guard);guard.release();
}
struct IOMemoryDescriptor {
    int rc=0,calls=0,drops=0;
    bool block=false;
    std::promise<void> entered;
    std::future<void> proceed;
    int complete(){++calls;if(block) {assert(!locked);entered.set_value();proceed.wait();}return rc;}
    void release(){++drops;assert(calls==1&&!rc);}
};
struct NativeAdrenoMemory {
    IOMemoryDescriptor *imported_=nullptr,*descriptor_=nullptr;
    bool prepared_=true,device_references_=false,quarantined_=false,write_combined_=false,system_=false;
    size_t n=big;
    size_t bytes()const{return n;}
    int releaseSystemInto(void*){return release();}
    int release(){
        if(quarantined_||device_references_)return kIOReturnBusy;
        if(imported_){assert(locked);if(imported_->complete()) {quarantined_=true;return failure;}imported_->release();imported_=nullptr;}
        n=0;return 0;
    }
    int releaseCloseDescriptorInto(IOMemoryDescriptor**);
};
@@STAGE@@
struct NativeAdrenoAbiBoFree{uint64_t handle;};
struct VM {int rc=0,count=0;int unmap(uint64_t){assert(locked);++count;return rc;}};
struct Submit {int count=0;void retireCompleted(){assert(locked);++count;}};
static void noteFreeRefused(bool,uint64_t,int){}
static void noteImportState(uint64_t,int){}
struct NativeAdrenoUserClient {
    struct Entry{
        bool imported=true,unreleasable=false,mapped_state=true,used=true;
        unsigned mapping_leases=0;uint64_t handle=91,mapped=19,iova=777;
        IOMemoryDescriptor *closeDescriptor=nullptr;NativeAdrenoMemory memory;
    } entries[2];
    Submit submit;VM vm;
    Submit* submit_=&submit;VM* vm_=&vm;
    bool open_=true;void *freed_pages_=nullptr;IOMemoryDescriptor **freed_import_=nullptr;
    Entry *find(uint64_t h){assert(locked);for(auto&e:entries)if(e.used&&e.handle==h)return &e;return nullptr;}
    void clear(Entry&e){assert(locked);e.used=false;e.handle=0;}
    int freeBo(const NativeAdrenoAbiBoFree*,IOMemoryDescriptor** =nullptr);
    int finishImportFree(uint64_t,IOMemoryDescriptor*,int);
};
@@BODY@@
struct Conn {NativeAdrenoUserClient obj;NativeAdrenoUserClient *core_=&obj;bool unwiringImport_=false,closing_=false,closeActive_=false;
void close(){IOLockLock(g.lock);@@CLOSE@@}
};
struct BoTiming {bool operation=true;unsigned unwire=0;
void lock(){IOLockLock(g.lock);}void unlock(){IOLockUnlock(g.lock);}static uint64_t now(){return 123;}};
int freeOne(Conn *connection,uint64_t freedHandle){
    IOMemoryDescriptor *retiredImport=nullptr;
    int status; BoTiming timing;
    timing.lock();
    if(connection->closing_){timing.unlock();return kIOReturnNotReady;}
    auto*core=connection->core_;core->freed_import_=connection->unwiringImport_?nullptr:&retiredImport;
    NativeAdrenoAbiBoFree req{freedHandle};status=core->freeBo(&req);core->freed_import_=nullptr;
@@FINISH@@
    return status;
}
void test(bool err,bool race){
    Conn c;IOMemoryDescriptor a,b;
    auto &first=c.obj.entries[0];auto &second=c.obj.entries[1];
    first.memory.imported_=&a;second.handle=92;second.memory.imported_=&b;
    native_adreno_import_live[0]=2;
    std::promise<void> unblock;a.proceed=unblock.get_future();a.block=true;a.rc=err?failure:0;
    std::thread free([&]{assert(freeOne(&c,91)==a.rc);});
    a.entered.get_future().wait();
    IOLockLock(g.lock);assert(c.unwiringImport_&&first.used&&first.unreleasable&&first.closeDescriptor==&a&&!first.mapped_state&&first.mapping_leases==0);IOLockUnlock(g.lock);
    assert(freeOne(&c,91)==kIOReturnBusy);
    // A different handle makes progress while this BO's VM completion is paused.
    assert(freeOne(&c,92)==0&&b.drops==1);
    std::thread close;
    if(race){
        int old=closeSleeps.load();close=std::thread([&]{c.close();});
        while(closeSleeps.load()==old)std::this_thread::yield();
        assert(freeOne(&c,91)==kIOReturnNotReady);
    }
    unblock.set_value();free.join();if(race)close.join();
    assert(!c.unwiringImport_&&a.calls==1);
    assert(first.used==err && native_adreno_import_live[0]==int(err));
    if(err) {assert(first.closeDescriptor==&a&&first.unreleasable&&a.drops==0);if(!race)assert(freeOne(&c,91)==kIOReturnBusy);}
    else assert(a.drops==1&&first.closeDescriptor==nullptr);
}
void negative(){
    Conn c;IOMemoryDescriptor d,z;auto&e=c.obj.entries[0];e.memory.imported_=&d;
    IOLockLock(g.lock);
    assert(c.obj.finishImportFree(91,&d,0)==kIOReturnNotReady);
    IOLockUnlock(g.lock);
    e.mapping_leases=1;assert(freeOne(&c,91)==kIOReturnBusy&&d.calls==0);
    e.mapping_leases=0;c.obj.vm.rc=failure;assert(freeOne(&c,91)==failure&&d.calls==0);
    c.obj.vm.rc=0;e.memory.device_references_=true;assert(freeOne(&c,91)==kIOReturnBusy&&d.calls==0);
    e.memory.device_references_=false;e.memory.quarantined_=true;assert(freeOne(&c,91)==kIOReturnBusy&&d.calls==0);
    e.memory.quarantined_=false;e.memory.n=(16u<<20)-4096;
    assert(freeOne(&c,91)==0&&d.drops==1);
    e.used=true;e.handle=93;e.memory.n=big;e.memory.imported_=&z;e.unreleasable=false;
    NativeAdrenoAbiBoFree request{93};
    IOLockLock(g.lock);
    assert(c.obj.freeBo(&request,&e.closeDescriptor)==0&&e.closeDescriptor==&z&&z.calls==0);
    IOLockUnlock(g.lock);
}
int main(){negative();for(int i=0;i<120;i++) {test(i%2,i%3==0);}puts("PASS 120 real-method interleavings, close waits only for own detached import, failure retention, duplicate free, unrelated progress, bounds, live jobs, leases, legacy close handoff");}
