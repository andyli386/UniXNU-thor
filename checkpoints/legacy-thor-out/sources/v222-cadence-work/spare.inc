static constexpr size_t kRenderSpareBytes=64u*1024u*1024u;
static constexpr unsigned kRenderSpareRefillDelayMs=0;
static constexpr unsigned kRenderSpareQuietMs=500;

static constexpr unsigned kDemandQuietMs=3000;
static constexpr unsigned kDemandReclaimMs=5000;
static constexpr unsigned kDemandLifetimeMs=15u*60u*1000u;

static bool renderSpareHasHeadroom(unsigned blocks=1)
{
    const unsigned freePages=__atomic_load_n(&vm_page_free_count,__ATOMIC_RELAXED);
    const unsigned target=__atomic_load_n(&vm_page_free_target,__ATOMIC_RELAXED);
    return freePages>target && freePages-target>blocks*(kRenderSpareBytes/page_size);
}

static bool renderSpareNeedsFill()
{
    if(g.demand_spare)return !__atomic_load_n(&g.prepared_spares[0],__ATOMIC_ACQUIRE);
    for(auto &slot:g.prepared_spares)if(!__atomic_load_n(&slot,__ATOMIC_ACQUIRE))return true;
    return false;
}

static void enterRenderSpareAfter(unsigned delayMs)
{
    uint64_t deadline;
    clock_interval_to_deadline(delayMs,kMillisecondScale,&deadline);
    thread_call_enter1_delayed(g.prewarm_call,nullptr,deadline);
}

static void scheduleRenderSpare(unsigned delayMs)
{
    if(!g.prewarm_call || !renderSpareNeedsFill())return;
    bool idle=false;
    if(!__atomic_compare_exchange_n(&g.prewarm_pending,&idle,true,false,
        __ATOMIC_ACQ_REL,__ATOMIC_RELAXED))return;
    if(g.demand_spare)delayMs=kDemandQuietMs;
    if(delayMs)enterRenderSpareAfter(delayMs);
    else thread_call_enter(g.prewarm_call);
}

static bool renderSpareTouchActive(unsigned quietMs=kRenderSpareQuietMs)
{
#if PONG_GUEST_22H374
    if(!&pong_touch_last_event_time)return g.demand_spare;
    const uint64_t touch=pong_touch_last_event_time();
    if(!touch)return false;
    const uint64_t now=mach_absolute_time();
    if(touch>=now)return true;
    uint64_t age;
    absolutetime_to_nanoseconds(now-touch,&age);
    return age<uint64_t(quietMs)*NSEC_PER_MSEC;
#else
    return false;
#endif
}

static bool demandSpareMayContinue()
{
    return renderSpareHasHeadroom(2) && !renderSpareTouchActive(kDemandQuietMs);
}

static void armSpareReclaim()
{
    uint64_t deadline;
    clock_interval_to_deadline(kDemandReclaimMs,kMillisecondScale,&deadline);
    thread_call_enter1_delayed(g.spare_reclaim,nullptr,deadline);
}

static void reclaimDemandSpare(thread_call_param_t,thread_call_param_t)
{
    NativeAdrenoSystemPages *discarded=nullptr;
    uint64_t age=0;
    IOSimpleLockLock(g.spare_lock);
    auto *pages=__atomic_load_n(&g.prepared_spares[0],__ATOMIC_RELAXED);
    if(pages) {
        const uint64_t now=mach_absolute_time();
        if(now>=g.spare_published_at)absolutetime_to_nanoseconds(now-g.spare_published_at,&age);
        if(!renderSpareHasHeadroom() || age>=uint64_t(kDemandLifetimeMs)*NSEC_PER_MSEC) {
            discarded=pages;
            __atomic_store_n(&g.prepared_spares[0],nullptr,__ATOMIC_RELEASE);
        }
    }
    IOSimpleLockUnlock(g.spare_lock);
    if(discarded) {
        NativeAdrenoMemory::discardSystem(discarded);
        IODelete(discarded,NativeAdrenoSystemPages,1);
        static unsigned receipts;
        if(gBoTiming && BoTiming::take(receipts,8))
            IOLog("PONG GPU DEMAND SPARE V219: reclaimed age_ms=%llu\n",(unsigned long long)(age/NSEC_PER_MSEC));
    } else if(pages)armSpareReclaim();
}

static void prepareRenderSpare(thread_call_param_t,thread_call_param_t)
{
    bool published=false;
    if(pong_adreno_native_healthy() && renderSpareHasHeadroom(g.demand_spare?3:1) && renderSpareNeedsFill()) {
        if(g.demand_spare && renderSpareTouchActive(kDemandQuietMs)) {
            // Give an ongoing gesture two chances to go idle; later demand
            // will request another attempt if this burst never goes quiet.
            if(++g.quiet_deferrals<=2) {enterRenderSpareAfter(kDemandQuietMs);return;}
        } else if(!g.demand_spare && renderSpareTouchActive()) {
            static unsigned deferred;
            if(gBoTiming && BoTiming::take(deferred,16))
                IOLog("PONG GPU PREWARM V176: phase=defer-touch retry_ms=%u\n",kRenderSpareQuietMs);
            // Retain the pending claim across the delayed requeue so a new
            // consumer cannot schedule another refill during the quiet window.
            enterRenderSpareAfter(kRenderSpareQuietMs);
            return;
        } else {
            const uint64_t began=gBoTiming?BoTiming::now():0;
            auto *pages=IONew(NativeAdrenoSystemPages,1);
            IOReturn status=kIOReturnNoMemory;
            if(pages) {
                *pages={};
                status=g.demand_spare?NativeAdrenoMemory::prepareSystem(kRenderSpareBytes,pages,demandSpareMayContinue):
                    NativeAdrenoMemory::prepareSystem(kRenderSpareBytes,pages);
                if(!status && g.demand_spare && !demandSpareMayContinue())status=kIOReturnAborted;
                if(!status) {
                    if(g.demand_spare) {
                        IOSimpleLockLock(g.spare_lock);
                        if(!__atomic_load_n(&g.prepared_spares[0],__ATOMIC_RELAXED)) {
                            g.spare_published_at=mach_absolute_time();
                            g.spare_yielded_to_demand=false;
                            __atomic_store_n(&g.prepared_spares[0],pages,__ATOMIC_RELEASE);
                            published=true;
                        }
                        IOSimpleLockUnlock(g.spare_lock);
                    } else {
                        // Transfer the entire backing, including any prepared spans.
                        for(auto &slot:g.prepared_spares) {
                            NativeAdrenoSystemPages *expected=nullptr;
                            if(__atomic_compare_exchange_n(&slot,&expected,pages,false,
                                __ATOMIC_RELEASE,__ATOMIC_RELAXED)) {
                                published=true;
                                break;
                            }
                        }
                    }
                }
                if(!published) {
                    NativeAdrenoMemory::discardSystem(pages);
                    IODelete(pages,NativeAdrenoSystemPages,1);
                }
            }
            static unsigned reported;
            if(gBoTiming && BoTiming::take(reported,16)) {
                IOLog("PONG GPU PREWARM: 64 MiB status=0x%x ready=%u elapsed_us=%llu\n",
                    static_cast<unsigned>(status),published?1u:0u,
                    (unsigned long long)(BoTiming::now()-began));
            }
        }
    }
    g.quiet_deferrals=0;
    __atomic_store_n(&g.prewarm_pending,false,__ATOMIC_RELEASE);
    if(published && g.demand_spare)armSpareReclaim();
    // Fill the other slot serially, including when a racing consumer
    // took the freshly published buffer before pending was cleared.
    if(published)scheduleRenderSpare(kRenderSpareRefillDelayMs);
}

#if PONG_GUEST_22H374
extern "C" void thread_get_thread_name(thread_t thread,char *name);
#endif

static bool renderRoomWorker()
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
    IOLog("PONG GPU PREWARM: 64 MiB %s pid=%d status=0x%x role=%s tid=%llu\n",
        action,proc_selfpid(),static_cast<unsigned>(status),
        role,static_cast<unsigned long long>(thread_tid(current_thread())));
}

enum class RenderSpareClaim { Empty, Held, Taken };

static RenderSpareClaim takeRenderSpare(NativeAdrenoSystemPages &pages,bool backgroundRoom)
{
    NativeAdrenoSystemPages *claimed=nullptr;
    if(g.demand_spare) {
        IOSimpleLockLock(g.spare_lock);
        // Give on-demand allocations one opportunity to take the prepared block.
        // A second room request or low VM headroom may use it immediately.
        if(backgroundRoom && !g.spare_yielded_to_demand && renderSpareHasHeadroom(2) &&
           __atomic_load_n(&g.prepared_spares[0],__ATOMIC_RELAXED)) {
            g.spare_yielded_to_demand=true;
            IOSimpleLockUnlock(g.spare_lock);
            return RenderSpareClaim::Held;
        }
        claimed=__atomic_exchange_n(&g.prepared_spares[0],nullptr,__ATOMIC_ACQ_REL);
        IOSimpleLockUnlock(g.spare_lock);
    } else {
        for(auto &slot:g.prepared_spares) {
            claimed=__atomic_exchange_n(&slot,nullptr,__ATOMIC_ACQ_REL);
            if(claimed)break;
        }
    }
    if(!claimed)return RenderSpareClaim::Empty;
    pages=*claimed;
    *claimed={};
    IODelete(claimed,NativeAdrenoSystemPages,1);
    static unsigned reported;
    if(gBoTiming && BoTiming::take(reported,24)) {
        reportRenderSpareRequest("consumed",kIOReturnSuccess);
    }
    scheduleRenderSpare(kRenderSpareRefillDelayMs);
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
}

