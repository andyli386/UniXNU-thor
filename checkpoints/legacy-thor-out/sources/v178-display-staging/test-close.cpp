
#include <cassert>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <cstdint>
using std::size_t;
using IOReturn=int;
enum {kIOReturnSuccess=0,kIOReturnNotReady=1,kIOReturnBadArgument=2,kIOReturnBusy=3,kIOReturnTimeout=4};
void IOLog(const char*,...) {}
uint64_t now(void*) {
    return std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
struct NativeAdrenoRingClock {uint64_t(*now_us)(void*)=now; void *cookie=nullptr; void(*idle)(void*)=nullptr;};
struct IOMemoryDescriptor {
    unsigned completeCount=0, releaseCount=0;
    IOReturn result=0;
    bool wait=false, started=false, resume=false;
    std::mutex lock;
    std::condition_variable cv;
    IOReturn complete() {
        ++completeCount;
        std::unique_lock<std::mutex> guard(lock);
        if(wait) {
            started=true;
            cv.notify_all();
            cv.wait(guard,[&]{return resume;});
        }
        return result;
    }
    void release() {++releaseCount;}
};
struct IOBufferMemoryDescriptor : IOMemoryDescriptor {};
struct NativeAdrenoMemory {
    IOBufferMemoryDescriptor *descriptor_=nullptr;
    IOMemoryDescriptor *imported_=nullptr;
    bool prepared_=false, quarantined_=false, system_=false;
    unsigned device_references_=0;
    bool write_combined_=false;
    IOReturn releaseCloseDescriptorInto(IOMemoryDescriptor **);
    IOReturn release() {
        if(quarantined_ || device_references_)return kIOReturnBusy;
        IOMemoryDescriptor *descriptor = imported_ ? imported_ : descriptor_;
        if(descriptor) {
            if(prepared_ && descriptor->complete())return kIOReturnBusy;
            descriptor->release();
        }
        imported_=nullptr;descriptor_=nullptr;prepared_=false;
        return 0;
    }
};
struct Submit {
    unsigned drains=0;
    IOReturn waitAll(const NativeAdrenoRingClock*,unsigned) {++drains;return 0;}
    IOReturn waitRange(unsigned,unsigned,const NativeAdrenoRingClock*,unsigned) {assert(drains); return 0;}
};
constexpr unsigned NativeAdrenoMaxClients=8, NativeAdrenoAbiMaxQueues=4;
struct NativeAdrenoAbiBoFree {uint64_t handle;};
struct NativeAdrenoUserClient {
    struct Entry {NativeAdrenoMemory memory; uint64_t handle=0; bool used=false; unsigned mapping_leases=0; IOMemoryDescriptor *closeDescriptor=nullptr;};
    struct Queue {};
    bool open_=true,scoped_=true,used_=true;
    size_t entry_count_=2;
    unsigned queue_base_=0;
    Queue queues_[NativeAdrenoAbiMaxQueues]{};
    Submit *submit_=nullptr;
    Entry entries[2];
    Entry* entryAt(size_t index) {return &entries[index];}
    size_t liveObjects() const {return unsigned(entries[0].used)+unsigned(entries[1].used);}
    uint64_t windowPeak() {return 0;}
    IOReturn freeBo(const NativeAdrenoAbiBoFree *request,IOMemoryDescriptor **out) {
        Entry &e=entries[request->handle];
        assert(!e.mapping_leases);
        const auto result=out ? e.memory.releaseCloseDescriptorInto(out) : e.memory.release();
        if(!result)e.used=false;
        return result;
    }
    IOReturn close() {assert(!liveObjects() && !entries[0].closeDescriptor && !entries[1].closeDescriptor);open_=false;return 0;}
    IOReturn releaseAll(const NativeAdrenoRingClock *,uint32_t,bool stageCloseDescriptors=false);
    IOReturn completeCloseDescriptors(size_t &,size_t &);
};
struct AGXDeviceUserClient;
struct NativeAdrenoClientRecord {unsigned closes=0,slot=0,peak_mib=0;};
NativeAdrenoClientRecord *clientRecord(const char*) {return nullptr;}
unsigned takeGpuCloseReceipt() {return 1;}
bool gBoTiming=true;
struct {
    std::mutex lockObject;
    std::mutex *lock=&lockObject;
    NativeAdrenoRingClock clock;
    Submit *submit=nullptr;
    bool kernel_client=false,slots[NativeAdrenoMaxClients]{};
    unsigned closed=0;
} g;
AGXDeviceUserClient *gMailboxOwner=nullptr;
struct {unsigned closes=0;} native_adreno_metal_diag;
void IOLockLock(std::mutex *mutex) {mutex->lock();}
void IOLockUnlock(std::mutex *mutex) {mutex->unlock();}
void IOSleep(unsigned) {}
void pong_scanout_disconnect(void*) {}
bool pong_adreno_native_healthy() {return true;}
#define IONewData(type, count) (new type[count])
#define IODeleteData(pointer, type, count) (delete[] pointer)
struct AGXDeviceUserClient {
    char name_[2]="x";
    unsigned slot_=0;
    bool handoffOnly_=false,closeActive_=false,closing_=false,live_=true,kernel_=false;
    void* handoffTask_=nullptr;
    NativeAdrenoUserClient *core_=nullptr;
    IOReturn revokeResult=0;
    bool terminated=false;
    IOReturn dropViews(unsigned) {return revokeResult;}
    void release() {}
    void terminate() {terminated=true;}
    IOReturn clientClose();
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
        if(!entry || !entry->closeDescriptor)continue;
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
IOReturn AGXDeviceUserClient::clientClose()
{
    const unsigned receipt=gBoTiming && name_[0]?takeGpuCloseReceipt():0;
    const uint64_t entered=receipt?g.clock.now_us(g.clock.cookie):0;
    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=begin client=%s slot=%u\n",
        receipt,name_,slot_);
    IOLockLock(g.lock);
    if(closeActive_) {
        IOLockUnlock(g.lock);
        return kIOReturnBusy;
    }
    closeActive_=true;
    __atomic_store_n(&closing_,true,__ATOMIC_RELEASE);
    IOLockUnlock(g.lock);
    if(handoffOnly_ && handoffTask_) {pong_scanout_disconnect(handoffTask_);handoffTask_=nullptr;}
    const IOReturn unmap=dropViews(0);
    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=views status=0x%x elapsed_us=%llu\n",
        receipt,static_cast<unsigned>(unmap),
        static_cast<unsigned long long>(g.clock.now_us(g.clock.cookie)-entered));
    if(unmap) {
        IOLockLock(g.lock);
        closeActive_=false;
        IOLockUnlock(g.lock);
        return unmap;
    }
    IOLockLock(g.lock);
    IOReturn status=kIOReturnSuccess, drainStatus=kIOReturnNotReady;
    uint64_t drainTime=0, releaseTime=0, unwireTime=0;
    size_t unwireAttempts=0, unwireFailures=0;
    bool releaseAttempted=false;
    AGXDeviceUserClient *mailbox=nullptr;
    if(gMailboxOwner==this) {mailbox=gMailboxOwner;gMailboxOwner=nullptr;}
    if(live_) {
        const uint64_t peak=core_->windowPeak();
        /* This client's unmaps alter the same table used by every other
         * client. Drain globally, yielding the gate between polls. Waiting
         * for two seconds inside releaseAll used to block every GPU caller
         * and could still unmap while another client's work was in flight. */
        const uint64_t began=g.clock.now_us(g.clock.cookie);
        for(;;) {
            status=pong_adreno_native_healthy()?g.submit->waitAll(&g.clock,0):kIOReturnNotReady;
            if(status!=kIOReturnTimeout || g.clock.now_us(g.clock.cookie)-began>=500000)break;
            IOLockUnlock(g.lock);
            if(g.clock.idle)g.clock.idle(g.clock.cookie);else IOSleep(1);
            IOLockLock(g.lock);
        }
        const uint64_t drained=receipt?g.clock.now_us(g.clock.cookie):0;
        if(receipt) {
            drainStatus=status;
            drainTime=drained-began;
        }
        if(!status) {
            releaseAttempted=true;
            status=core_->releaseAll(&g.clock,0,true);
            const uint64_t detached=receipt?g.clock.now_us(g.clock.cookie):0;
            if(receipt)releaseTime=detached-drained;
            // Even a partial release can have retired descriptors. Keep
            // the connection closed to new calls while the VM unwires them.
            IOLockUnlock(g.lock);
            const IOReturn unwire=core_->completeCloseDescriptors(unwireAttempts,unwireFailures);
            if(receipt)unwireTime=g.clock.now_us(g.clock.cookie)-detached;
            IOLockLock(g.lock);
            if(!status)status=unwire;
            if(!status)status=core_->close();
        }
        /* A failed teardown leaves the objects live and the slot taken: nothing is forced or reused. */
        if(!status) {
            live_=false;
            if(kernel_)g.kernel_client=false;else if(slot_<NativeAdrenoMaxClients)g.slots[slot_]=false;
            ++g.closed;native_adreno_metal_diag.closes=native_adreno_metal_diag.closes+1;
            if(NativeAdrenoClientRecord *record=clientRecord(name_)) {
                record->closes=record->closes+1;record->slot=0xff;
                if(peak>>20>record->peak_mib)record->peak_mib=uint32_t(peak>>20);
            }
        }
    }
    closeActive_=false;
    IOLockUnlock(g.lock);
    if(receipt && unwireAttempts)IOLog("PONG GPU CLOSE V178: id=%u descriptors=%zu failures=%zu unwire_us=%llu\n",
        receipt,unwireAttempts,unwireFailures,static_cast<unsigned long long>(unwireTime));
    if(unwireFailures)IOLog("Pong Adreno: close retained %zu VM descriptors after unwire failure\n",unwireFailures);
    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=end drain_status=0x%x status=0x%x "
        "drain_us=%llu release_attempted=%u release_us=%llu elapsed_us=%llu\n",
        receipt,static_cast<unsigned>(drainStatus),static_cast<unsigned>(status),
        static_cast<unsigned long long>(drainTime),releaseAttempted?1u:0u,
        static_cast<unsigned long long>(releaseTime),
        static_cast<unsigned long long>(g.clock.now_us(g.clock.cookie)-entered));
    if(mailbox)mailbox->release();
    if(!status)terminate();
    return status;
}
int main() {
    Submit submit;
    g.submit=&submit;
    NativeAdrenoUserClient core;
    core.submit_=&submit;
    IOBufferMemoryDescriptor system;
    IOMemoryDescriptor imported;
    core.entries[0].used=core.entries[1].used=true;
    core.entries[0].memory={&system,nullptr,true,false,true,0};
    core.entries[1].memory={nullptr,&imported,true,false,false,0};
    core.entries[1].handle=1;
    AGXDeviceUserClient connection;
    connection.core_=&core;
    g.slots[0]=true;
    connection.revokeResult=kIOReturnBusy;
    assert(connection.clientClose()==kIOReturnBusy && !submit.drains && !system.completeCount && !imported.completeCount && g.slots[0]);
    connection.revokeResult=0;
    system.wait=true;
    imported.result=kIOReturnBusy; // keep the VM reference on failure.
    IOReturn status=-1;
    std::thread closing([&]{status=connection.clientClose();});
    {
        std::unique_lock<std::mutex> guard(system.lock);
        assert(system.cv.wait_for(guard,std::chrono::seconds(2),[&]{return system.started;}));
    }
    assert(g.lock->try_lock()); // another GPU caller can take the gate during VM complete().
    assert(!core.liveObjects() && g.slots[0]);
    assert(connection.closing_ && connection.closeActive_);
    g.lock->unlock();
    assert(connection.clientClose()==kIOReturnBusy); // no duplicate detach or termination.
    {
        std::lock_guard<std::mutex> guard(system.lock);
        system.resume=true;
        system.cv.notify_all();
    }
    closing.join();
    assert(status==kIOReturnBusy && !connection.terminated);
    assert(system.completeCount==1 && system.releaseCount==1);
    assert(imported.completeCount==1 && imported.releaseCount==0);
    assert(connection.live_ && !connection.closeActive_ && g.slots[0]);
    assert(!core.entries[0].closeDescriptor && core.entries[1].closeDescriptor==&imported);
    imported.result=0;
    assert(!connection.clientClose() && connection.terminated && !connection.live_ && !g.slots[0]);
    assert(imported.completeCount==2 && imported.releaseCount==1);
    NativeAdrenoUserClient partial;
    partial.submit_=&submit;
    AGXDeviceUserClient second;
    second.core_=&partial;
    system.wait=false;
    partial.entries[0].used=partial.entries[1].used=true;
    partial.entries[0].memory={&system,nullptr,true,false,true,0};
    partial.entries[1].memory={nullptr,&imported,true,false,false,1};
    partial.entries[1].handle=1;
    g.slots[0]=true;
    assert(second.clientClose()==kIOReturnBusy);
    assert(system.completeCount==2 && system.releaseCount==2);
    assert(imported.completeCount==2 && imported.releaseCount==1);
    assert(partial.liveObjects()==1 && second.live_ && g.slots[0] && !second.terminated && !second.closeActive_);
}
