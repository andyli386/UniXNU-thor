from pathlib import Path
root=Path("/__THOR_ARCHIVE__/THOR_LEGACY/thor-v178-commits/PongAdreno/submit")
def change(name, old, new):
    target=root/name
    source=target.read_text()
    if source.count(old)!=1:
        raise SystemExit(f"{name}: expected one instance of {old[:75]!r}, saw {source.count(old)}")
    target.write_text(source.replace(old,new))
change("NativeAdrenoMemory.h",
"    IOReturn releaseSystemInto(NativeAdrenoSystemPages *);",
"""    IOReturn releaseSystemInto(NativeAdrenoSystemPages *);
    // During connection teardown, transfer a prepared VM descriptor only
    // after the user views, device references and GPU mapping are gone.
    IOReturn releaseCloseDescriptorInto(IOMemoryDescriptor **);""")
change("NativeAdrenoMemory.cpp",
"IOReturn NativeAdrenoMemory::holdForDevice()",
"""IOReturn NativeAdrenoMemory::releaseCloseDescriptorInto(IOMemoryDescriptor **out)
{
    if(!out || !prepared_ || device_references_ || quarantined_ ||
        (!imported_ && (!system_ || !descriptor_)))return release();
    *out=imported_?imported_:descriptor_;
    imported_=nullptr;
    descriptor_=nullptr;
    prepared_=false;
    return release();
}
IOReturn NativeAdrenoMemory::holdForDevice()""")
change("NativeAdrenoUserClient.h",
"    IOReturn releaseAll(const NativeAdrenoRingClock *,uint32_t timeout_us);",
"""    struct CloseDescriptors {
        IOMemoryDescriptor **entries;
        size_t capacity;
        size_t count=0;
    };
    // Optional caller-owned list for completing prepared VM descriptors
    // after leaving the shared device gate, even if teardown stops early.
    IOReturn releaseAll(const NativeAdrenoRingClock *,uint32_t timeout_us,
        CloseDescriptors *detached=nullptr);""")
change("NativeAdrenoUserClient.h",
"    IOReturn freeBo(const NativeAdrenoAbiBoFree *);",
"    IOReturn freeBo(const NativeAdrenoAbiBoFree *,IOMemoryDescriptor **close_descriptor=nullptr);")
change("NativeAdrenoUserClient.cpp",
"IOReturn NativeAdrenoUserClient::releaseAll(const NativeAdrenoRingClock *clock,uint32_t timeout_us)",
"""IOReturn NativeAdrenoUserClient::releaseAll(const NativeAdrenoRingClock *clock,uint32_t timeout_us,
    CloseDescriptors *detached)""")
change("NativeAdrenoUserClient.cpp",
"""        status=freeBo(&request);
        if(status)return status;""",
"""        IOMemoryDescriptor *descriptor=nullptr;
        IOMemoryDescriptor **out=detached && detached->count<detached->capacity?&descriptor:nullptr;
        status=freeBo(&request,out);
        if(descriptor)detached->entries[detached->count++]=descriptor;
        if(status)return status;""")
change("NativeAdrenoUserClient.cpp",
"IOReturn NativeAdrenoUserClient::freeBo(const NativeAdrenoAbiBoFree *request)",
"""IOReturn NativeAdrenoUserClient::freeBo(const NativeAdrenoAbiBoFree *request,
    IOMemoryDescriptor **close_descriptor)""")
change("NativeAdrenoUserClient.cpp",
"    const IOReturn release=freed_pages_?entry->memory.releaseSystemInto(freed_pages_):entry->memory.release();",
"""    IOReturn release;
    if(close_descriptor)release=entry->memory.releaseCloseDescriptorInto(close_descriptor);
    else if(freed_pages_)release=entry->memory.releaseSystemInto(freed_pages_);
    else release=entry->memory.release();""")
change("NativeAdrenoPublish.cpp",
"    bool closing_=false;",
"""    bool closing_=false;
    bool closeActive_=false; // Protected by the shared device gate.""")
change("NativeAdrenoPublish.cpp",
"""    if(handoffOnly_ && handoffTask_) {pong_scanout_disconnect(handoffTask_);handoffTask_=nullptr;}
    IOLockLock(g.lock);
    closing_=true;
    IOLockUnlock(g.lock);
    const IOReturn unmap=dropViews(0);""",
"""    IOLockLock(g.lock);
    if(closeActive_) {
        IOLockUnlock(g.lock);
        return kIOReturnBusy;
    }
    closeActive_=true;
    __atomic_store_n(&closing_,true,__ATOMIC_RELEASE);
    // No more BOs can be admitted once the connection is marked closing.
    const size_t liveObjects=live_?core_->liveObjects():0;
    IOLockUnlock(g.lock);
    if(handoffOnly_ && handoffTask_) {pong_scanout_disconnect(handoffTask_);handoffTask_=nullptr;}
    const IOReturn unmap=dropViews(0);""")
change("NativeAdrenoPublish.cpp",
"""    if(unmap)return unmap;
    IOLockLock(g.lock);
    IOReturn status""",
"""    if(unmap) {
        IOLockLock(g.lock);
        closeActive_=false;
        IOLockUnlock(g.lock);
        return unmap;
    }
    auto **descriptors=liveObjects?IONewData(IOMemoryDescriptor *,liveObjects):nullptr;
    NativeAdrenoUserClient::CloseDescriptors detached{descriptors,descriptors?liveObjects:0};
    IOLockLock(g.lock);
    IOReturn status""")
change("NativeAdrenoPublish.cpp",
"            status=core_->releaseAll(&g.clock,0);",
"            status=core_->releaseAll(&g.clock,0,descriptors?&detached:nullptr);")
change("NativeAdrenoPublish.cpp",
"""    IOLockUnlock(g.lock);
    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=end""",
"""    IOLockUnlock(g.lock);
    const uint64_t unwireBegan=receipt?g.clock.now_us(g.clock.cookie):0;
    size_t unwireFailures=0;
    for(size_t i=0;i<detached.count;++i) {
        auto *descriptor=detached.entries[i];
        const IOReturn result=descriptor->complete();
        if(!result)descriptor->release();
        else {
            // Retain a still-wired descriptor on an unexpected VM failure,
            // as the other detached task-page cleanup path does.
            ++unwireFailures;
        }
    }
    if(descriptors)IODeleteData(descriptors,IOMemoryDescriptor *,liveObjects);
    if(receipt && detached.count)IOLog("PONG GPU CLOSE V178: id=%u descriptors=%zu failures=%zu unwire_us=%llu\\n",
        receipt,detached.count,unwireFailures,
        static_cast<unsigned long long>(g.clock.now_us(g.clock.cookie)-unwireBegan));
    if(unwireFailures)IOLog("Pong Adreno: close retained %zu VM descriptors after unwire failure\\n",unwireFailures);
    IOLockLock(g.lock);
    closeActive_=false;
    IOLockUnlock(g.lock);
    if(receipt)IOLog("PONG GPU CLOSE V175: id=%u phase=end""")

