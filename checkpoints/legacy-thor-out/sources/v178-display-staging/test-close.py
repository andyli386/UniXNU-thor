from pathlib import Path
import subprocess
root=Path("/__THOR_ARCHIVE__/THOR_LEGACY/thor-v178-commits/PongAdreno/submit")
def extract(filename, symbol):
    src=(root/filename).read_text()
    start=src.index(symbol)
    end=src.index("\n}\n", start)+2
    return src[start:end]
free_bo=extract("NativeAdrenoUserClient.cpp","IOReturn NativeAdrenoUserClient::freeBo(")
assert free_bo.index("entry->mapping_leases") < free_bo.index("vm_->unmap(") < free_bo.index("releaseCloseDescriptorInto(")
release_list=extract("NativeAdrenoUserClient.cpp","IOReturn NativeAdrenoUserClient::releaseAll(")
complete_close=extract("NativeAdrenoUserClient.cpp","IOReturn NativeAdrenoUserClient::completeCloseDescriptors(")
release_descriptor=extract("NativeAdrenoMemory.cpp","IOReturn NativeAdrenoMemory::releaseCloseDescriptorInto(")
close_client=extract("NativeAdrenoPublish.cpp","IOReturn AGXDeviceUserClient::clientClose()")
source=r'''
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
'''
source+=release_descriptor+"\n"+release_list+"\n"+complete_close+"\n"+close_client+r'''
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
'''
cpp=Path("test-close.cpp")
cpp.write_text(source)
subprocess.run(["/usr/bin/clang++","-std=c++17","-arch","arm64","-Wall","-Wextra","-Werror","-pthread",str(cpp),"-o","test-close"],check=True)
subprocess.run(["./test-close"],check=True)
print("PASS production close bodies: revocation failure, both detached backing types, gate release during blocked unwire, duplicate close, complete failure retaining reference and retry, and partial teardown.")

