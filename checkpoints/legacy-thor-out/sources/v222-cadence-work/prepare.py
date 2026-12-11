from pathlib import Path
import difflib
import shutil
p=Path(__file__).resolve().parent
base=p.parent/'v221-unified'
rel=Path('device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp')
orig=(base/rel).read_text()
s=orig
def edit(before,after):
    global s
    assert s.count(before)==1, before
    s=s.replace(before,after)
edit('    uint64_t spare_published_at=0;', '''    uint64_t spare_published_at=0;
    bool spare_yielded_to_demand=false; // Accessed under spare_lock for this publication.''')
edit('                            g.spare_published_at=mach_absolute_time();','''                            g.spare_published_at=mach_absolute_time();
                            g.spare_yielded_to_demand=false;''')
start=s.index('static void reportRenderSpareRequest(')
end=s.index('    IOLog("PONG GPU PREWARM: 64 MiB %s',start)
s=s[:start]+'''static bool renderRoomWorker()
{
#if PONG_GUEST_22H374
    char name[MAXTHREADNAMESIZE]={};
    thread_get_thread_name(current_thread(),name);
    return !strcmp(name,"metal2vulkan-room");
#else
    return false;
#endif
}

static void reportRenderSpareRequest(const char *action,IOReturn status)
{
    const char *role=renderRoomWorker()?"room":"other";
'''+s[end:]
edit('consumed?"consumed":"direct miss",proc_selfpid(),static_cast<unsigned>(status),\n        role,static_cast<unsigned long long>(thread_tid(thread))','action,proc_selfpid(),static_cast<unsigned>(status),\n        role,static_cast<unsigned long long>(thread_tid(current_thread()))')
edit('static bool takeRenderSpare(NativeAdrenoSystemPages &pages)','''enum class RenderSpareClaim { Empty, Held, Taken };

static RenderSpareClaim takeRenderSpare(NativeAdrenoSystemPages &pages,bool backgroundRoom)''')
edit('        claimed=__atomic_exchange_n(&g.prepared_spares[0],nullptr,__ATOMIC_ACQ_REL);','''        // Give on-demand allocations one opportunity to take the prepared block.
        // A second room request or low VM headroom may use it immediately.
        if(backgroundRoom && !g.spare_yielded_to_demand && renderSpareHasHeadroom(2) &&
           __atomic_load_n(&g.prepared_spares[0],__ATOMIC_RELAXED)) {
            g.spare_yielded_to_demand=true;
            IOSimpleLockUnlock(g.spare_lock);
            return RenderSpareClaim::Held;
        }
        claimed=__atomic_exchange_n(&g.prepared_spares[0],nullptr,__ATOMIC_ACQ_REL);''')
edit('    if(!claimed)return false;\n    pages=*claimed;', '    if(!claimed)return RenderSpareClaim::Empty;\n    pages=*claimed;')
edit('reportRenderSpareRequest(true,kIOReturnSuccess);','reportRenderSpareRequest("consumed",kIOReturnSuccess);')
edit('    scheduleRenderSpare(kRenderSpareRefillDelayMs);\n    return true;\n}', '''    scheduleRenderSpare(kRenderSpareRefillDelayMs);
    return RenderSpareClaim::Taken;
}

static IOReturn prepareRenderPages(size_t bytes,const char *client,NativeAdrenoSystemPages &pages)
{
    if(!g.prewarm_call || bytes!=kRenderSpareBytes || strcmp(client,"backboardd"))
        return NativeAdrenoMemory::prepareSystem(bytes,&pages);

    const auto claim=takeRenderSpare(pages,g.demand_spare && renderRoomWorker());
    if(claim==RenderSpareClaim::Taken)return kIOReturnSuccess;
    const IOReturn status=NativeAdrenoMemory::prepareSystem(bytes,&pages);
    // If wiring failed, a still-available prepared backing serves the room
    // worker too. Failed preparation leaves pages empty.
    if(status && claim==RenderSpareClaim::Held &&
       takeRenderSpare(pages,false)==RenderSpareClaim::Taken)return kIOReturnSuccess;

    static unsigned misses;
    if(gBoTiming && BoTiming::take(misses,24))
        reportRenderSpareRequest(claim==RenderSpareClaim::Held?"held for demand":"direct miss",status);
    if(!g.demand_spare || status==kIOReturnSuccess)scheduleRenderSpare(kRenderSpareRefillDelayMs);
    return status;
}''')
start=s.index('                const bool eligible=g.prewarm_call')
end=s.index('                if(timing.operation)timing.prep=',start)
s=s[:start]+'''                const IOReturn prepared=prepareRenderPages(size_t(request.bytes),connection->name_,pages);
'''+s[end:]
dst=p/rel
dst.parent.mkdir(parents=True,exist_ok=True)
dst.write_text(s)
(p/'0001-prefer-demand-for-prepared-64m.patch').write_text(''.join(difflib.unified_diff(orig.splitlines(keepends=True),s.splitlines(keepends=True),fromfile='a/'+str(rel),tofile='b/'+str(rel))))
