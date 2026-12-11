from pathlib import Path
import difflib,shutil
p=Path(__file__).resolve().parent
ref=p.parent/'v222-unified'
d=Path('device/drivers/PongAdreno/submit')
names=('NativeAdrenoPublish.cpp','NativeAdrenoUserClient.cpp','NativeAdrenoUserClient.h')
shutil.copytree(ref/d,p/d,dirs_exist_ok=True)
def change(name,old,new):
    f=p/d/name;s=f.read_text()
    assert s.count(old)==1,(name,old[:100],s.count(old))
    f.write_text(s.replace(old,new))
pub,user,h=names
change(h,'NativeAdrenoSystemPages *freed_pages_=nullptr;', '''NativeAdrenoSystemPages *freed_pages_=nullptr;
    IOMemoryDescriptor **freed_import_=nullptr;''')
change(h,'void collectFreedPages(NativeAdrenoSystemPages *pages) {freed_pages_=pages;}', '''void collectFreedPages(NativeAdrenoSystemPages *pages,IOMemoryDescriptor **import=nullptr) {
        freed_pages_=pages;
        freed_import_=import;
    }
    IOReturn finishImportFree(uint64_t handle,IOMemoryDescriptor *descriptor,IOReturn completion);''')
change(user,'else if(freed_pages_)release=entry->memory.releaseSystemInto(freed_pages_);', '''else if(freed_import_ && entry->imported && entry->memory.bytes()>=16u*1024u*1024u) {
        // Hardware and its mappings are retired. Reserve the live handle and
        // slot while the caller completes this import outside the GPU gate.
        release=entry->memory.releaseCloseDescriptorInto(&entry->closeDescriptor);
        if(!release && entry->closeDescriptor) {
            entry->unreleasable=true;
            *freed_import_=entry->closeDescriptor;
            return kIOReturnSuccess;
        }
    } else if(freed_pages_)release=entry->memory.releaseSystemInto(freed_pages_);''')
change(user,'IOReturn NativeAdrenoUserClient::submit(const NativeAdrenoAbiSubmit *request,', '''IOReturn NativeAdrenoUserClient::finishImportFree(uint64_t handle,IOMemoryDescriptor *descriptor,IOReturn completion)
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
IOReturn NativeAdrenoUserClient::submit(const NativeAdrenoAbiSubmit *request,''')
change(pub,'bool closeActive_=false; // Protected by the shared device gate.', '''bool closeActive_=false; // Protected by the shared device gate.
    bool unwiringImport_=false; // At most one ordinary import unwires outside the gate per connection.''')
change(pub,'__atomic_store_n(&closing_,true,__ATOMIC_RELEASE);\n    IOLockUnlock(g.lock);','''__atomic_store_n(&closing_,true,__ATOMIC_RELEASE);
    // Stop new calls before waiting. The finishing BoFree only needs g.lock.
    while(unwiringImport_)IOLockSleep(g.lock,&unwiringImport_,THREAD_UNINT);
    IOLockUnlock(g.lock);''')
change(pub,'NativeAdrenoSystemPages pages{},freed{};', '''NativeAdrenoSystemPages pages{},freed{};
        IOMemoryDescriptor *retiredImport=nullptr;
        uint64_t freedHandle=0;''')
change(pub,'timing.unmapped_system=connection->core_->canFreeUnmappedSystemBo(request.handle);','''freedHandle=request.handle;
                timing.unmapped_system=connection->core_->canFreeUnmappedSystemBo(request.handle);''')
change(pub,'if(method==NativeAdrenoMethodBoFree)connection->core_->collectFreedPages(&freed);','''if(method==NativeAdrenoMethodBoFree)
                connection->core_->collectFreedPages(&freed,connection->unwiringImport_?nullptr:&retiredImport);''')
change(pub,'        timing.unlock();\n        NativeAdrenoMemory::discardSystem(&pages);','''        if(retiredImport) {
            connection->unwiringImport_=true;
            timing.unlock();
            const uint64_t start=timing.operation?BoTiming::now():0;
            const IOReturn completion=retiredImport->complete();
            if(start)timing.unwire=BoTiming::now()-start;
            timing.lock();
            status=connection->core_->finishImportFree(freedHandle,retiredImport,completion);
            connection->unwiringImport_=false;
            IOLockWakeup(g.lock,&connection->unwiringImport_,false);
            timing.unlock();
            if(!status) {
                const uint64_t began=timing.operation?BoTiming::now():0;
                retiredImport->release();
                if(began)timing.unwire+=BoTiming::now()-began;
            }
        } else {
            timing.unlock();
        }
        NativeAdrenoMemory::discardSystem(&pages);''')
patch=[]
for n in names:
    a=ref/d/n;b=p/d/n
    patch+=difflib.unified_diff(a.read_text().splitlines(True),b.read_text().splitlines(True),'a/'+str(d/n),'b/'+str(d/n))
(p/'0001-unwire-large-imports-outside-gpu-gate.patch').write_text(''.join(patch))
