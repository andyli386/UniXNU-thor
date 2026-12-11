static constexpr size_t kRenderSpareBytes=64u*1024u*1024u;
static constexpr unsigned kRenderSpareRefillDelayMs=0;
static constexpr unsigned kRenderSpareQuietMs=500;

static bool renderSpareHasHeadroom()
{
    const unsigned freePages=__atomic_load_n(&vm_page_free_count,__ATOMIC_RELAXED);
    const unsigned target=__atomic_load_n(&vm_page_free_target,__ATOMIC_RELAXED);
    return freePages>target && freePages-target>kRenderSpareBytes/page_size;
}

static bool renderSpareNeedsFill()
{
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
    if(delayMs)enterRenderSpareAfter(delayMs);
    else thread_call_enter(g.prewarm_call);
}

static bool renderSpareTouchActive()
{
#if PONG_GUEST_22H374
    if(!&pong_touch_last_event_time)return false;
    const uint64_t touch=pong_touch_last_event_time();
    if(!touch)return false;
    const uint64_t now=mach_absolute_time();
    if(touch>=now)return true;
    uint64_t age;
    absolutetime_to_nanoseconds(now-touch,&age);
    return age<uint64_t(kRenderSpareQuietMs)*NSEC_PER_MSEC;
#else
    return false;
#endif
}

static void prepareRenderSpare(thread_call_param_t,thread_call_param_t)
{
    bool published=false;
    if(pong_adreno_native_healthy() && renderSpareHasHeadroom() && renderSpareNeedsFill()) {
        if(renderSpareTouchActive()) {
            static unsigned deferred;
            if(gBoTiming && BoTiming::take(deferred,16))
                IOLog("PONG GPU PREWARM V176: phase=defer-touch retry_ms=%u\n",kRenderSpareQuietMs);
            // Retain the pending claim across the delayed requeue so a new
            // consumer cannot schedule another refill during the quiet window.
            enterRenderSpareAfter(kRenderSpareQuietMs);
            return;
        }
        const uint64_t began=gBoTiming?BoTiming::now():0;
        auto *pages=IONew(NativeAdrenoSystemPages,1);
        IOReturn status=kIOReturnNoMemory;
        if(pages) {
            *pages={};
            status=NativeAdrenoMemory::prepareSystem(kRenderSpareBytes,pages);
            if(!status) {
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
    __atomic_store_n(&g.prewarm_pending,false,__ATOMIC_RELEASE);
    // Fill the other slot serially, including when a racing consumer
    // took the freshly published buffer before pending was cleared.
    if(published)scheduleRenderSpare(kRenderSpareRefillDelayMs);
}

