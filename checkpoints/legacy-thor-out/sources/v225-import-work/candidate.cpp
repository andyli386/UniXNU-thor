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
IOReturn NativeAdrenoMemory::releaseCloseDescriptorInto(IOMemoryDescriptor **out)
{
    if(!out || !prepared_ || device_references_ || quarantined_ ||
        (write_combined_ && !system_) ||
        (!imported_ && (!system_ || !descriptor_)))return release();
    // With no descriptors and no legacy page cache-mode transition,
    // release() now only updates local accounting and cannot fail.
    *out=imported_?imported_:descriptor_;
    imported_=nullptr;
    descriptor_=nullptr;
    prepared_=false;
    return release();
}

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
IOReturn NativeAdrenoUserClient::freeBo(const NativeAdrenoAbiBoFree *request,
    IOMemoryDescriptor **close_descriptor)
{
    native_adreno_trace_stage=1;
    if(!request)return kIOReturnBadArgument;
    if(!open_)return kIOReturnNotReady;
    Entry *entry=find(request->handle);
    if(!entry)return kIOReturnBadArgument;
    // A failed ordinary VM completion left this import detached from the GPU.
    // Close can take that existing reference for its out-of-gate retry.
    const bool stagedImport=close_descriptor==&entry->closeDescriptor &&
        entry->closeDescriptor && entry->imported && entry->unreleasable && !entry->mapped_state;
    if(entry->unreleasable && !stagedImport) {noteFreeRefused(entry->imported,entry->handle,kIOReturnBusy);return kIOReturnBusy;}
    if(entry->mapping_leases) {noteFreeRefused(entry->imported,entry->handle,kIOReturnBusy);return kIOReturnBusy;}
    native_adreno_trace_stage=2;
    if(entry->mapped_state) {
        /* Completed jobs must not pin the buffer: retire what the CP has passed before the unmap decides. */
        submit_->retireCompleted(); /* a poisoned execbuf refuses and the unmap below stays refused too */
        native_adreno_trace_stage=3;
        const IOReturn unmap=vm_->unmap(entry->mapped);
        native_adreno_trace_stage=4;
        if(unmap) {noteFreeRefused(entry->imported,entry->handle,unmap);return unmap;}
        entry->mapped_state=false;entry->mapped=0;entry->iova=0;
    }
    IOReturn release;
    if(stagedImport)release=kIOReturnSuccess;
    else if(close_descriptor)release=entry->memory.releaseCloseDescriptorInto(close_descriptor);
    else if(freed_import_ && entry->imported && entry->memory.bytes()>=16u*1024u*1024u) {
        // Hardware and its mappings are retired. Reserve the live handle and
        // slot while the caller completes this import outside the GPU gate.
        release=entry->memory.releaseCloseDescriptorInto(&entry->closeDescriptor);
        if(!release && entry->closeDescriptor) {
            entry->unreleasable=true;
            *freed_import_=entry->closeDescriptor;
            return kIOReturnSuccess;
        }
    } else if(freed_pages_)release=entry->memory.releaseSystemInto(freed_pages_);
    else release=entry->memory.release();
    if(release) {noteFreeRefused(entry->imported,entry->handle,release);return release;}
    if(entry->imported) {native_adreno_import_live[0]=native_adreno_import_live[0]-1;noteImportState(entry->handle,2);}
    clear(*entry);
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoUserClient::finishImportFree(uint64_t handle,IOMemoryDescriptor *descriptor,IOReturn completion)
{
    Entry *entry=find(handle);
    if(!entry || !entry->unreleasable || !descriptor || entry->closeDescriptor!=descriptor)
        return kIOReturnNotReady;
    if(completion) {
        // As for release(), retain a failed wired import and reject reuse.
        noteFreeRefused(true,handle,completion);
        return completion;
    }
    // Transfer the completed descriptor reference to the caller for release.
    entry->closeDescriptor=nullptr;
    native_adreno_import_live[0]=native_adreno_import_live[0]-1;noteImportState(handle,2);
    clear(*entry);
    return kIOReturnSuccess;
}

IOReturn NativeAdrenoUserClient::releaseAll(const NativeAdrenoRingClock *clock,uint32_t timeout_us,
    bool stageCloseDescriptors)
{
    if(!open_)return kIOReturnNotReady;
    if(!clock)return kIOReturnBadArgument;
    IOReturn status=(scoped_ || used_)?submit_->waitRange(queue_base_,NativeAdrenoAbiMaxQueues,clock,timeout_us):kIOReturnSuccess;
    if(status)return status;
    for(size_t index=0;index<entry_count_;++index) {
        Entry *at=entryAt(index);
        if(!at || !at->used)continue;
        Entry &entry=*at;
        entry.mapping_leases=0;
        NativeAdrenoAbiBoFree request{entry.handle};
        status=freeBo(&request,stageCloseDescriptors?&entry.closeDescriptor:nullptr);
        if(status)return status;
    }
    for(size_t i=1;i<NativeAdrenoAbiMaxQueues;++i)queues_[i]=Queue{};
    return stageCloseDescriptors?kIOReturnSuccess:close();
}
IOReturn NativeAdrenoUserClient::completeCloseDescriptors(size_t &attempted,size_t &failures)
{
    IOReturn status=kIOReturnSuccess;
    for(size_t i=0;i<entry_count_;++i) {
        Entry *entry=entryAt(i);
        // A partial releaseAll may not have reached an ordinary failed import.
        // Its handle still owns the retry until close stages that slot.
        if(!entry || entry->used || !entry->closeDescriptor)continue;
        ++attempted;
        const IOReturn result=entry->closeDescriptor->complete();
        if(result) {
            // Keep failed descriptors wired and retained for a teardown retry.
            if(!status)status=result;
            ++failures;
            continue;
        }
        entry->closeDescriptor->release();
        entry->closeDescriptor=nullptr;
    }
    return status;
}

struct Conn {
    NativeAdrenoUserClient obj;NativeAdrenoUserClient *core_=&obj;
        unsigned pendingImportUnwires_=0; // One per detached live BO. Protected by g.lock.
    bool closing_=false,closeActive_=false;
    std::atomic<bool> pastWait=false;
    int closeNow(){
        IOLockLock(g.lock);
        if(closeActive_){IOLockUnlock(g.lock);return kIOReturnBusy;}
            closeActive_=true;
    __atomic_store_n(&closing_,true,__ATOMIC_RELEASE);
    // Stop new calls before waiting. The finishing BoFree only needs g.lock.
    while(pendingImportUnwires_)IOLockSleep(g.lock,&pendingImportUnwires_,THREAD_UNINT);
    IOLockUnlock(g.lock);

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
                    connection->core_->collectFreedPages(&freed,&retiredImport);
    NativeAdrenoAbiBoFree request{freedHandle};int status=connection->core_->freeBo(&request);
    connection->core_->collectFreedPages(nullptr);
            if(retiredImport) {
            ++connection->pendingImportUnwires_;
            timing.unlock();
            const uint64_t start=timing.operation?BoTiming::now():0;
            const IOReturn completion=retiredImport->complete();
            if(start)timing.unwire=BoTiming::now()-start;
            timing.lock();
            status=connection->core_->finishImportFree(freedHandle,retiredImport,completion);
            if(--connection->pendingImportUnwires_==0)
                IOLockWakeup(g.lock,&connection->pendingImportUnwires_,false);
            timing.unlock();
            if(!status) {
                const uint64_t began=timing.operation?BoTiming::now():0;
                retiredImport->release();
                if(began)timing.unwire+=BoTiming::now()-began;
            }
        } else {
            timing.unlock();
        }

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
    IOLockLock(g.lock);assert(!c.pastWait && c.pendingImportUnwires_==1);IOLockUnlock(g.lock);
    if(reverse){a.proceed.set_value();first.join();}else{b.proceed.set_value();second.join();}
    closer.join();assert(c.pastWait && c.pendingImportUnwires_==0 && !native_adreno_import_live[0]);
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
