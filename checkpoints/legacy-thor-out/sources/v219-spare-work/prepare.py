from pathlib import Path
import shutil,difflib
p=Path(__file__).resolve().parent
root=p.parent/'v218-unified/device/drivers/PongAdreno'
def apply(name,replacements):
 filename='submit/'+name
 before=(root/filename).read_text();s=before
 for src,dst in replacements:
  assert s.count(src)==1,(name,src[:55],s.count(src))
  s=s.replace(src,dst)
 f=p/'candidate'/filename;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s)
 prefix='device/drivers/PongAdreno/'+filename
 return ''.join(difflib.unified_diff(before.splitlines(True),s.splitlines(True),'a/'+prefix,'b/'+prefix))
patch=apply('NativeAdrenoMemory.h',[('    static void discardSystem(','''    // The optional callback is used only when making an unpublished idle spare.
    static IOReturn prepareSystem(size_t bytes,NativeAdrenoSystemPages *,bool (*mayContinue)());
    static void discardSystem(''')])
patch+=apply('NativeAdrenoMemory.cpp',[
('IOReturn NativeAdrenoMemory::prepareSystem(size_t bytes,NativeAdrenoSystemPages *out)\n{','''IOReturn NativeAdrenoMemory::prepareSystem(size_t bytes,NativeAdrenoSystemPages *out)
{
    return prepareSystem(bytes,out,nullptr);
}

IOReturn NativeAdrenoMemory::prepareSystem(size_t bytes,NativeAdrenoSystemPages *out,bool (*mayContinue)())
{'''),
('''    IOReturn status=descriptor->prepare();
    uint64_t checkpoint''','''    if(mayContinue && !mayContinue()) {descriptor->release();return kIOReturnAborted;}
    IOReturn status=descriptor->prepare();
    uint64_t checkpoint'''),
('''        const size_t batchStart=offset;
        size_t count=0;''','''        // VM wiring is synchronous. Check again after it and between cache
        // batches to stop background work when input or pressure intervenes.
        if(mayContinue && !mayContinue()) {status=kIOReturnAborted;break;}
        const size_t batchStart=offset;
        size_t count=0;''')])
patch+=apply('NativeAdrenoPublish.cpp',[
('''    bool prewarm_pending=false;
''','''    bool prewarm_pending=false;
    bool demand_spare=false;
    unsigned quiet_deferrals=0;  // Only the single prewarm worker modifies this.
    thread_call_t spare_reclaim=nullptr;
    uint64_t spare_published_at=0;
'''),
('''static bool renderSpareHasHeadroom()''','''static constexpr unsigned kDemandQuietMs=3000;
static constexpr unsigned kDemandReclaimMs=5000;
static constexpr unsigned kDemandLifetimeMs=15u*60u*1000u;

static bool renderSpareHasHeadroom(unsigned blocks=1)'''),
('''freePages-target>kRenderSpareBytes/page_size;''','''freePages-target>blocks*(kRenderSpareBytes/page_size);'''),
('''    for(auto &slot:g.prepared_spares)if(!__atomic_load_n(&slot,__ATOMIC_ACQUIRE))return true;''','''    if(g.demand_spare)return !__atomic_load_n(&g.prepared_spares[0],__ATOMIC_ACQUIRE);
    for(auto &slot:g.prepared_spares)if(!__atomic_load_n(&slot,__ATOMIC_ACQUIRE))return true;'''),
('''    if(delayMs)enterRenderSpareAfter(delayMs);''','''    if(g.demand_spare)delayMs=kDemandQuietMs;
    if(delayMs)enterRenderSpareAfter(delayMs);'''),
('''static bool renderSpareTouchActive()''','''static bool renderSpareTouchActive(unsigned quietMs=kRenderSpareQuietMs)'''),
('''    if(!&pong_touch_last_event_time)return false;''','''    if(!&pong_touch_last_event_time)return g.demand_spare;'''),
('''    return age<uint64_t(kRenderSpareQuietMs)*NSEC_PER_MSEC;''','''    return age<uint64_t(quietMs)*NSEC_PER_MSEC;'''),
('''static void prepareRenderSpare(thread_call_param_t,thread_call_param_t)''','''static bool demandSpareMayContinue()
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
    // Foreground consumers and reclamation compete for the pointer itself.
    // Only the winner may access or free the descriptor.
    auto *pages=__atomic_load_n(&g.prepared_spares[0],__ATOMIC_ACQUIRE);
    if(!pages)return;
    const uint64_t now=mach_absolute_time();
    const uint64_t born=__atomic_load_n(&g.spare_published_at,__ATOMIC_ACQUIRE);
    uint64_t age=0;
    if(now>=born)absolutetime_to_nanoseconds(now-born,&age);
    if(!renderSpareHasHeadroom() || age>=uint64_t(kDemandLifetimeMs)*NSEC_PER_MSEC) {
        if(__atomic_compare_exchange_n(&g.prepared_spares[0],&pages,nullptr,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
            NativeAdrenoMemory::discardSystem(pages);
            IODelete(pages,NativeAdrenoSystemPages,1);
            static unsigned receipts;
            if(gBoTiming && BoTiming::take(receipts,8))
                IOLog("PONG GPU DEMAND SPARE V219: reclaimed age_ms=%llu\\n",age/NSEC_PER_MSEC);
        }
    } else armSpareReclaim();
}

static void prepareRenderSpare(thread_call_param_t,thread_call_param_t)'''),
('''if(pong_adreno_native_healthy() && renderSpareHasHeadroom() && renderSpareNeedsFill()) {
        if(renderSpareTouchActive()) {''','''if(pong_adreno_native_healthy() && renderSpareHasHeadroom(g.demand_spare?3:1) && renderSpareNeedsFill()) {
        if(g.demand_spare && renderSpareTouchActive(kDemandQuietMs)) {
            // Give an ongoing gesture two chances to go idle; later demand
            // will request another attempt if this burst never goes quiet.
            if(++g.quiet_deferrals<=2) {enterRenderSpareAfter(kDemandQuietMs);return;}
        } else if(!g.demand_spare && renderSpareTouchActive()) {'''),
('''            return;
        }
        const uint64_t began=gBoTiming?BoTiming::now():0;''','''            return;
        } else {
        const uint64_t began=gBoTiming?BoTiming::now():0;'''),
('''            status=NativeAdrenoMemory::prepareSystem(kRenderSpareBytes,pages);
            if(!status) {''','''            status=g.demand_spare?NativeAdrenoMemory::prepareSystem(kRenderSpareBytes,pages,demandSpareMayContinue):
                NativeAdrenoMemory::prepareSystem(kRenderSpareBytes,pages);
            if(!status && g.demand_spare && !demandSpareMayContinue())status=kIOReturnAborted;
            if(!status) {
                if(g.demand_spare)__atomic_store_n(&g.spare_published_at,mach_absolute_time(),__ATOMIC_RELEASE);'''),
('''                for(auto &slot:g.prepared_spares) {
                    NativeAdrenoSystemPages *expected=nullptr;''','''                const size_t slots=g.demand_spare?1:sizeof(g.prepared_spares)/sizeof(g.prepared_spares[0]);
                for(size_t i=0;i<slots;++i) {
                    auto &slot=g.prepared_spares[i];
                    NativeAdrenoSystemPages *expected=nullptr;'''),
('''    __atomic_store_n(&g.prewarm_pending,false,__ATOMIC_RELEASE);''','''        }
    g.quiet_deferrals=0;
    __atomic_store_n(&g.prewarm_pending,false,__ATOMIC_RELEASE);
    if(published && g.demand_spare)armSpareReclaim();'''),
('''                    scheduleRenderSpare(kRenderSpareRefillDelayMs);
                }
                if(timing.operation)''','''                    if(!g.demand_spare || prepared==kIOReturnSuccess)
                        scheduleRenderSpare(kRenderSpareRefillDelayMs);
                }
                if(timing.operation)'''),
('''    if(prewarm && thor) {
        g.prewarm_call=''','''    if(prewarm && thor) {
        g.demand_spare=prewarm==2;
        if(g.demand_spare)
            g.spare_reclaim=thread_call_allocate_with_options(reclaimDemandSpare,nullptr,
                THREAD_CALL_PRIORITY_LOW,THREAD_CALL_OPTIONS_ONCE);
        if(!g.demand_spare || g.spare_reclaim)
            g.prewarm_call='''),
('''            IOLog("PONG GPU PREWARM: policy slots=%zu refill_delay_ms=%u\\n",
                sizeof(g.prepared_spares)/sizeof(g.prepared_spares[0]),kRenderSpareRefillDelayMs);''','''            if(g.demand_spare)
                IOLog("PONG GPU DEMAND SPARE V219: slots=1 quiet_ms=%u reclaim_ms=%u lifetime_ms=%u\\n",
                    kDemandQuietMs,kDemandReclaimMs,kDemandLifetimeMs);
            else IOLog("PONG GPU PREWARM: policy slots=%zu refill_delay_ms=%u\\n",
                    sizeof(g.prepared_spares)/sizeof(g.prepared_spares[0]),kRenderSpareRefillDelayMs);'''),
('''        scheduleRenderSpare(2000);''','''        if(!g.demand_spare)scheduleRenderSpare(2000);''')])
(p/'single-demand-spare.patch').write_text(patch)
