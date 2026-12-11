from pathlib import Path
root=Path("/__THOR_ARCHIVE__/THOR_LEGACY/thor-v178-commits/PongAdreno/submit")
def change(name, old, new):
    target=root/name
    source=target.read_text()
    if source.count(old)!=1:
        raise SystemExit(f"{name}: expected one instance of {old[:75]!r}, saw {source.count(old)}")
    target.write_text(source.replace(old,new))
change("NativeAdrenoMemory.cpp",
"    if(!out || !prepared_ || device_references_ || quarantined_ ||\n        (!imported_ && (!system_ || !descriptor_)))return release();",
"""    if(!out || !prepared_ || device_references_ || quarantined_ ||
        (write_combined_ && !system_) ||
        (!imported_ && (!system_ || !descriptor_)))return release();
    // With no descriptors and no legacy page cache-mode transition,
    // release() now only updates local accounting and cannot fail.""")
change("NativeAdrenoUserClient.h",
"        NativeAdrenoMemory memory;",
"""        NativeAdrenoMemory memory;
        // Teardown keeps the detached descriptor in its existing BO entry.
        // A closing client cannot publish any new entries.
        IOMemoryDescriptor *closeDescriptor=nullptr;""")
change("NativeAdrenoUserClient.h",
"""    struct CloseDescriptors {
        IOMemoryDescriptor **entries;
        size_t capacity;
        size_t count=0;
    };
    // Optional caller-owned list for completing prepared VM descriptors
    // after leaving the shared device gate, even if teardown stops early.
    IOReturn releaseAll(const NativeAdrenoRingClock *,uint32_t timeout_us,
        CloseDescriptors *detached=nullptr);""",
"""    // A staged close holds prepared descriptors until the caller finishes
    // VM completion outside the device gate, then calls close().
    IOReturn releaseAll(const NativeAdrenoRingClock *,uint32_t timeout_us,
        bool stageCloseDescriptors=false);
    IOReturn completeCloseDescriptors(size_t &attempted,size_t &failures);""")
change("NativeAdrenoUserClient.cpp",
'#include "NativeAdrenoUserClient.h"',
'#include "NativeAdrenoUserClient.h"\n#include <IOKit/IOMemoryDescriptor.h>')
change("NativeAdrenoUserClient.cpp",
"    for(size_t i=0;i<EntryChunks;++i)if(entries_[i])IODeleteData(entries_[i],Entry,EntryChunk);",
"""    for(size_t i=0;i<entry_count_;++i) {
        const Entry *entry=entryAt(i);
        if(entry && entry->closeDescriptor)return kIOReturnBusy;
    }
    for(size_t i=0;i<EntryChunks;++i)if(entries_[i])IODeleteData(entries_[i],Entry,EntryChunk);""")
change("NativeAdrenoUserClient.cpp",
"IOReturn NativeAdrenoUserClient::releaseAll(const NativeAdrenoRingClock *clock,uint32_t timeout_us,\n    CloseDescriptors *detached)",
"IOReturn NativeAdrenoUserClient::releaseAll(const NativeAdrenoRingClock *clock,uint32_t timeout_us,\n    bool stageCloseDescriptors)")
change("NativeAdrenoUserClient.cpp",
"""        IOMemoryDescriptor *descriptor=nullptr;
        IOMemoryDescriptor **out=detached && detached->count<detached->capacity?&descriptor:nullptr;
        status=freeBo(&request,out);
        if(descriptor)detached->entries[detached->count++]=descriptor;""",
"        status=freeBo(&request,stageCloseDescriptors?&entry.closeDescriptor:nullptr);")
change("NativeAdrenoUserClient.cpp",
"""    for(size_t i=1;i<NativeAdrenoAbiMaxQueues;++i)queues_[i]=Queue{};
    return close();
}
NativeAdrenoMemory *""",
"""    for(size_t i=1;i<NativeAdrenoAbiMaxQueues;++i)queues_[i]=Queue{};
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
NativeAdrenoMemory *""")
change("NativeAdrenoPublish.cpp",
"""    // No more BOs can be admitted once the connection is marked closing.
    const size_t liveObjects=live_?core_->liveObjects():0;
""","")
change("NativeAdrenoPublish.cpp",
"""    auto **descriptors=liveObjects?IONewData(IOMemoryDescriptor *,liveObjects):nullptr;
    NativeAdrenoUserClient::CloseDescriptors detached{descriptors,descriptors?liveObjects:0};
""","")
change("NativeAdrenoPublish.cpp",
"""    uint64_t drainTime=0, releaseTime=0;""",
"""    uint64_t drainTime=0, releaseTime=0, unwireTime=0;
    size_t unwireAttempts=0, unwireFailures=0;""")
change("NativeAdrenoPublish.cpp",
"""            status=core_->releaseAll(&g.clock,0,descriptors?&detached:nullptr);
            if(receipt)releaseTime=g.clock.now_us(g.clock.cookie)-drained;
        }
        /* A failed teardown""",
"""            status=core_->releaseAll(&g.clock,0,true);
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
        /* A failed teardown""")
start="""    IOLockUnlock(g.lock);
    const uint64_t unwireBegan="""
stop="""    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=end"""
file=root/"NativeAdrenoPublish.cpp"
source=file.read_text()
begin=source.index(start)
end=source.index(stop,begin)
source=source[:begin]+"""    closeActive_=false;
    IOLockUnlock(g.lock);
    if(receipt && unwireAttempts)IOLog("PONG GPU CLOSE V178: id=%u descriptors=%zu failures=%zu unwire_us=%llu\\n",
        receipt,unwireAttempts,unwireFailures,static_cast<unsigned long long>(unwireTime));
    if(unwireFailures)IOLog("Pong Adreno: close retained %zu VM descriptors after unwire failure\\n",unwireFailures);
"""+source[end:]
file.write_text(source)

