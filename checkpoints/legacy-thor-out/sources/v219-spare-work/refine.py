from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
d=p/'candidate/submit/NativeAdrenoPublish.cpp'
s=d.read_text()
s=s.replace('    uint64_t spare_published_at=0;', '''    IOLock *spare_lock=nullptr; // Protects only demand-slot publication, reclamation and claim.
    uint64_t spare_published_at=0;''')
i=s.index('    // Foreground consumers and reclamation');j=s.index('\n}',i)
s=s[:i]+'''    NativeAdrenoSystemPages *discarded=nullptr;
    uint64_t age=0;
    IOLockLock(g.spare_lock);
    auto *pages=__atomic_load_n(&g.prepared_spares[0],__ATOMIC_RELAXED);
    if(pages) {
        const uint64_t now=mach_absolute_time();
        if(now>=g.spare_published_at)absolutetime_to_nanoseconds(now-g.spare_published_at,&age);
        if(!renderSpareHasHeadroom() || age>=uint64_t(kDemandLifetimeMs)*NSEC_PER_MSEC) {
            discarded=pages;
            __atomic_store_n(&g.prepared_spares[0],nullptr,__ATOMIC_RELEASE);
        }
    }
    IOLockUnlock(g.spare_lock);
    if(discarded) {
        NativeAdrenoMemory::discardSystem(discarded);
        IODelete(discarded,NativeAdrenoSystemPages,1);
        static unsigned receipts;
        if(gBoTiming && BoTiming::take(receipts,8))
            IOLog("PONG GPU DEMAND SPARE V219: reclaimed age_ms=%llu\\n",(unsigned long long)(age/NSEC_PER_MSEC));
    } else if(pages)armSpareReclaim();'''+s[j:]
i=s.index('                if(g.demand_spare)__atomic_store');j=s.index('\n            }',i)
s=s[:i]+'''                if(g.demand_spare) {
                    IOLockLock(g.spare_lock);
                    if(!__atomic_load_n(&g.prepared_spares[0],__ATOMIC_RELAXED)) {
                        g.spare_published_at=mach_absolute_time();
                        __atomic_store_n(&g.prepared_spares[0],pages,__ATOMIC_RELEASE);
                        published=true;
                    }
                    IOLockUnlock(g.spare_lock);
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
                }'''+s[j:]
i=s.index('        const uint64_t began=gBoTiming?',s.index('static void prepareRenderSpare(thread_call_param_t'))
j=s.index('    }\n        }\n    g.quiet_deferrals',i)
chunk=s[i:j]
s=s[:i]+''.join('    '+l if l.strip() else l for l in chunk.splitlines(True))+'        }\n    }\n'+s[j+len('    }\n        }\n'):]
s=s.replace('''    for(auto &slot:g.prepared_spares) {
        claimed=__atomic_exchange_n(&slot,nullptr,__ATOMIC_ACQ_REL);
        if(claimed)break;
    }''','''    if(g.demand_spare) {
        IOLockLock(g.spare_lock);
        claimed=__atomic_exchange_n(&g.prepared_spares[0],nullptr,__ATOMIC_ACQ_REL);
        IOLockUnlock(g.spare_lock);
    } else {
        for(auto &slot:g.prepared_spares) {
            claimed=__atomic_exchange_n(&slot,nullptr,__ATOMIC_ACQ_REL);
            if(claimed)break;
        }
    }''')
s=s.replace('''        if(g.demand_spare)
            g.spare_reclaim=thread_call_allocate_with_options(reclaimDemandSpare,nullptr,
                THREAD_CALL_PRIORITY_LOW,THREAD_CALL_OPTIONS_ONCE);
        if(!g.demand_spare || g.spare_reclaim)
            g.prewarm_call=thread_call_allocate_with_options(prepareRenderSpare,nullptr,
            THREAD_CALL_PRIORITY_LOW,THREAD_CALL_OPTIONS_ONCE);''','''        if(g.demand_spare) {
            g.spare_lock=IOLockAlloc();
            if(g.spare_lock)
                g.spare_reclaim=thread_call_allocate_with_options(reclaimDemandSpare,nullptr,
                    THREAD_CALL_PRIORITY_LOW,THREAD_CALL_OPTIONS_ONCE);
        }
        if(!g.demand_spare || g.spare_reclaim)
            g.prewarm_call=thread_call_allocate_with_options(prepareRenderSpare,nullptr,
                THREAD_CALL_PRIORITY_LOW,THREAD_CALL_OPTIONS_ONCE);
        if(g.demand_spare && !g.prewarm_call && g.spare_lock) {
            if(g.spare_reclaim) {thread_call_free(g.spare_reclaim);g.spare_reclaim=nullptr;}
            IOLockFree(g.spare_lock);
            g.spare_lock=nullptr;
        }''')
for op in ("Alloc","Free","Lock","Unlock"):
    s=s.replace("IOLock"+op+"(g.spare_lock", "IOSimpleLock"+op+"(g.spare_lock")
s=s.replace("IOLock *spare_lock", "IOSimpleLock *spare_lock").replace("g.spare_lock=IOLockAlloc()", "g.spare_lock=IOSimpleLockAlloc()")
d.write_text(s)
changes=[]
for f in sorted((p/'candidate/submit').glob('*')):
 n='device/drivers/PongAdreno/submit/'+f.name
 a=(p.parent/'v218-unified'/n).read_text().splitlines(True)
 changes+=difflib.unified_diff(a,f.read_text().splitlines(True),'a/'+n,'b/'+n)
(p/'single-demand-spare.patch').write_text(''.join(changes))
