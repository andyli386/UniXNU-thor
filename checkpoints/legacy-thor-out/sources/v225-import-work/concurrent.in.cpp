#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <future>
#include <mutex>
#include <thread>
using IOReturn=int;
enum {kIOReturnSuccess,kIOReturnBusy,kIOReturnNotReady,kIOReturnBadArgument,failure};
constexpr unsigned big=18432000, NativeAdrenoAbiMaxQueues=2;
static thread_local bool locked=false;
static std::mutex shared;
static std::condition_variable cv;
static struct {std::mutex *lock=&shared;} g;
static std::atomic<unsigned> waiting=0;
enum {THREAD_UNINT};
void IOLockLock(std::mutex *l){assert(!locked);l->lock();locked=true;}
void IOLockUnlock(std::mutex *l){assert(locked);locked=false;l->unlock();}
void IOLockWakeup(std::mutex*,void*,bool){assert(locked);cv.notify_all();}
void IOLockSleep(std::mutex *l,void*,int){assert(locked);++waiting;std::unique_lock<std::mutex> guard(*l,std::adopt_lock);cv.wait(guard);guard.release();}
static int native_adreno_trace_stage,native_adreno_import_live[2];
static void noteFreeRefused(bool,uint64_t,int){}
static void noteImportState(uint64_t,int){}
struct IOMemoryDescriptor {
    int firstRc=0,retryRc=0,calls=0,drops=0;bool block=false;
    std::promise<void> entered,proceed;
    int complete(){
        ++calls;
        if(block && calls==1){assert(!locked && "ordinary overlapping import unwired under GPU gate");entered.set_value();proceed.get_future().wait();}
        return calls==1?firstRc:retryRc;
    }
    void release(){assert(drops==0);++drops;}
};
struct NativeAdrenoMemory {
    IOMemoryDescriptor *imported_=nullptr,*descriptor_=nullptr;
    bool prepared_=true,device_references_=false,quarantined_=false,write_combined_=false,system_=false;
    size_t n=big;
    size_t bytes()const{return n;}
    int releaseSystemInto(void*){return release();}
    int release(){
        if(quarantined_||device_references_)return kIOReturnBusy;
        if(imported_){assert(locked);int c=imported_->complete();if(c){quarantined_=true;return c;}imported_->release();imported_=nullptr;}
        n=0;return 0;
    }
    int releaseCloseDescriptorInto(IOMemoryDescriptor**);
};
@@STAGE@@
struct NativeAdrenoAbiBoFree{uint64_t handle;};
struct NativeAdrenoRingClock{};
struct VM {int rc=0;int unmap(uint64_t){assert(locked);return rc;}};
struct Submit {
    void retireCompleted(){assert(locked);}
    int waitRange(uint32_t,unsigned,const NativeAdrenoRingClock*,uint32_t){assert(locked);return 0;}
};
struct NativeAdrenoUserClient {
    struct Entry {
        bool imported=true,unreleasable=false,mapped_state=true,used=true;
        unsigned mapping_leases=0;uint64_t handle=0,mapped=19,iova=777;
        IOMemoryDescriptor *closeDescriptor=nullptr;NativeAdrenoMemory memory;
    } entries[3];
    struct Queue{} queues_[NativeAdrenoAbiMaxQueues];
    Submit submit;VM vm;Submit* submit_=&submit;VM* vm_=&vm;
    bool open_=true,scoped_=true,used_=true;size_t entry_count_=3;uint32_t queue_base_=0;
    void *freed_pages_=nullptr;IOMemoryDescriptor **freed_import_=nullptr;
    NativeAdrenoUserClient(){for(unsigned i=0;i<3;i++)entries[i].handle=91+i;}
    Entry* entryAt(size_t i){return &entries[i];}
    Entry* find(uint64_t h){assert(locked);for(auto&e:entries)if(e.used&&e.handle==h)return &e;return nullptr;}
    void clear(Entry&e){assert(locked);e.used=false;e.handle=0;e.imported=false;e.unreleasable=false;}
    int close(){assert(locked);for(auto &e:entries)if(e.used||e.closeDescriptor)return kIOReturnBusy;return 0;}
    void collectFreedPages(void*p,IOMemoryDescriptor**d=nullptr){assert(locked);freed_pages_=p;freed_import_=d;}
    int freeBo(const NativeAdrenoAbiBoFree*,IOMemoryDescriptor** =nullptr);
    int finishImportFree(uint64_t,IOMemoryDescriptor*,int);
    int releaseAll(const NativeAdrenoRingClock*,uint32_t,bool);
    int completeCloseDescriptors(size_t&,size_t&);
};
@@BODY@@
@@CLOSEMETHODS@@
struct Conn {
    NativeAdrenoUserClient obj;NativeAdrenoUserClient *core_=&obj;
    @@COUNTER@@
    bool closing_=false,closeActive_=false;
    std::atomic<bool> pastWait=false;
    int closeNow(){
        IOLockLock(g.lock);
        if(closeActive_){IOLockUnlock(g.lock);return kIOReturnBusy;}
        @@CLOSEWAIT@@
        pastWait=true;
        NativeAdrenoRingClock clock;size_t tries=0,failures=0;
        IOLockLock(g.lock);int rc=obj.releaseAll(&clock,0,true);IOLockUnlock(g.lock);
        int c=obj.completeCloseDescriptors(tries,failures);if(!rc)rc=c;
        IOLockLock(g.lock);if(!rc)rc=obj.close();closeActive_=false;IOLockUnlock(g.lock);
        return rc;
    }
};
struct BoTiming {
    bool operation=true;unsigned unwire=0;
    void lock(){IOLockLock(g.lock);}void unlock(){IOLockUnlock(g.lock);}static uint64_t now(){return 100;}
};
int freeOne(Conn *connection,uint64_t freedHandle) {
    IOMemoryDescriptor *retiredImport=nullptr;int freed=0;BoTiming timing;
    timing.lock();
    if(connection->closing_){timing.unlock();return kIOReturnNotReady;}
    @@OFFER@@
    NativeAdrenoAbiBoFree request{freedHandle};int status=connection->core_->freeBo(&request);
    connection->core_->collectFreedPages(nullptr);
    @@FINISH@@
    return status;
}
static void concurrent(bool reverse,bool failed,bool retryFailed){
    Conn c;IOMemoryDescriptor a,b,small;
    auto &x=c.obj.entries[0],&y=c.obj.entries[1],&z=c.obj.entries[2];
    x.memory.imported_=&a;y.memory.imported_=&b;z.memory.imported_=&small;z.memory.n=4096;
    a.block=b.block=true;a.firstRc=failed?failure:0;a.retryRc=retryFailed?failure:0;
    native_adreno_import_live[0]=3;
    std::thread first([&]{assert(freeOne(&c,91)==a.firstRc);});a.entered.get_future().wait();
    std::thread second([&]{assert(freeOne(&c,92)==0);});b.entered.get_future().wait();
    assert(freeOne(&c,91)==kIOReturnBusy && freeOne(&c,92)==kIOReturnBusy);
    assert(freeOne(&c,93)==0); // The shared gate remains available to a third handle.
    auto before=waiting.load();int closed=-1;std::thread closer([&]{closed=c.closeNow();});
    while(waiting.load()==before)std::this_thread::yield();
    assert(freeOne(&c,92)==kIOReturnNotReady && c.closeNow()==kIOReturnBusy);
    if(reverse){b.proceed.set_value();second.join();}else{a.proceed.set_value();first.join();}
    IOLockLock(g.lock);assert(!c.pastWait && c.@@COUNTNAME@@==1);IOLockUnlock(g.lock);
    if(reverse){a.proceed.set_value();first.join();}else{b.proceed.set_value();second.join();}
    closer.join();assert(c.pastWait && c.@@COUNTNAME@@==0 && !native_adreno_import_live[0]);
    assert(b.calls==1 && b.drops==1 && small.calls==1 && small.drops==1);
    assert(a.calls==(failed?2:1));
    if(retryFailed){assert(closed==failure && a.drops==0 && x.closeDescriptor==&a);a.retryRc=0;assert(c.closeNow()==0 && a.calls==3);}
    else assert(closed==0);
    assert(a.drops==1 && !x.used && !x.closeDescriptor);
}
static void partial(){
    Conn c;IOMemoryDescriptor blocker,failed,last;auto &x=c.obj.entries[0],&y=c.obj.entries[1],&z=c.obj.entries[2];
    x.memory.imported_=&blocker;x.memory.device_references_=true;
    failed.firstRc=failure;y.memory.imported_=&failed;z.memory.imported_=&last;
    native_adreno_import_live[0]=3;
    assert(freeOne(&c,92)==failure && y.used && y.unreleasable && y.closeDescriptor==&failed);
    assert(c.closeNow()==kIOReturnBusy);
    assert(failed.calls==1 && !failed.drops && y.used && y.closeDescriptor==&failed && native_adreno_import_live[0]==3);
    x.memory.device_references_=false;
    assert(c.closeNow()==0 && failed.calls==2 && failed.drops==1 && !native_adreno_import_live[0]);
}
int main(){for(unsigned i=0;i<96;i++){concurrent(i&1,i%3!=0,i%3==2);}partial();puts("PASS 96 two-import overlaps with both finish orders, double close, small BO progress, duplicate free, ordinary failure and close retry, plus partial releaseAll preserving original owner");}
