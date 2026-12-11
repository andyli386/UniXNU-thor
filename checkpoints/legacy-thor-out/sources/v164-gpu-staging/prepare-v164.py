from pathlib import Path
import difflib
import hashlib
import json

out = Path(__file__).resolve().parent
source = out.parent / "v163-fence-pas/device/drivers/PongAdreno"
changed = {}

def replace(name, before, after):
    prior = changed.get(name, (source / name).read_text())
    if prior.count(before) != 1:
        raise RuntimeError(f"Invalid v163 source anchor: {name}: {before[:80]!r}")
    changed[name] = prior.replace(before, after)

cp = "PongAdrenoCp.cpp"
replace(cp, 'extern "C" uint64_t pong_adreno_first_fence_irq_us(uint64_t,uint64_t);',
'''extern "C" uint64_t pong_adreno_first_fence_irq_us(uint64_t,uint64_t);
extern "C" void pong_adreno_defer_completed_irq(uint64_t);''')
replace(cp, '''    const IOReturn status=gpu->irq.handle(&result);
    if(result.flags&NativeAdrenoIrqFence) {''', '''    const IOReturn status=gpu->irq.handle(&result);
    uint64_t fence_irq_us=0;
    if(result.flags&NativeAdrenoIrqFence) {
        fence_irq_us=now(nullptr);''')
replace(cp, '__atomic_store_n(&gpu->fence_irq_time_us[index%64],now(nullptr),__ATOMIC_RELAXED);',
               '__atomic_store_n(&gpu->fence_irq_time_us[index%64],fence_irq_us,__ATOMIC_RELAXED);')
replace(cp, '''    thread_wakeup(event_t(&gpu->irq_count));
}
static int publish_ring''', '''    thread_wakeup(event_t(&gpu->irq_count));
    if(fence_irq_us && !status && !(result.flags&NativeAdrenoIrqFatal))
        pong_adreno_defer_completed_irq(fence_irq_us);
}
static int publish_ring''')

pub = "submit/NativeAdrenoPublish.cpp"
replace(pub, 'extern "C" void proc_selfname(char *, int);', '''extern "C" void proc_selfname(char *, int);
extern "C" uint64_t pong_touch_last_event_time(void) __attribute__((weak_import));''')
replace(pub, '''} g;
static NativeAdrenoClientWindow clientWindow''', '''} g;

/* The IRQ path only schedules work. The usual gate, per-job fence check,
 * cache acquire and poisoning paths stay shared with synchronous retirement. */
static thread_call_t gCompletionCall=nullptr;
static uint64_t gCompletionIrqUs=0;
static uint64_t gCompletionPasses=0, gCompletionGateBusy=0, gCompletionJobs=0;

static void retireOnCompletionWorker(thread_call_param_t,thread_call_param_t)
{
    const uint64_t began=g.clock.now_us(g.clock.cookie);
    const uint64_t irq=__atomic_load_n(&gCompletionIrqUs,__ATOMIC_ACQUIRE);
    if(!IOLockTryLock(g.lock)) {
        __atomic_fetch_add(&gCompletionGateBusy,1,__ATOMIC_RELAXED);
        return;
    }
    size_t retired=0;
    uint32_t completed=0;
    IOReturn status=kIOReturnSuccess;
    const size_t outstanding=g.submit->outstanding();
    if(outstanding && pong_adreno_native_healthy() && !g.submit->poisoned()) {
        status=g.submit->retireCompleted("irq-worker");
        retired=outstanding-g.submit->outstanding();
        completed=g.ring->completedFence();
    }
    IOLockUnlock(g.lock);
    if(!retired && !status)return;

    const uint64_t pass=__atomic_add_fetch(&gCompletionPasses,1,__ATOMIC_RELAXED);
    const uint64_t jobs=__atomic_add_fetch(&gCompletionJobs,retired,__ATOMIC_RELAXED);
    if(pass<=6 || (pass%1024)==0) {
        const uint64_t end=g.clock.now_us(g.clock.cookie);
        IOLog("PONG GPU IRQ RETIRE V164: passes=%llu jobs=%llu busy=%llu completed=%u "
            "this_pass=%zu irq_hint_us=%llu start_us=%llu end_us=%llu status=0x%x\\\\n",
            static_cast<unsigned long long>(pass),static_cast<unsigned long long>(jobs),
            static_cast<unsigned long long>(__atomic_load_n(&gCompletionGateBusy,__ATOMIC_RELAXED)),
            completed,retired,static_cast<unsigned long long>(irq),static_cast<unsigned long long>(began),
            static_cast<unsigned long long>(end),static_cast<unsigned>(status));
    }
}
static NativeAdrenoClientWindow clientWindow'''.replace("\\\\n", "\\n"))
replace(pub, '''}
 
class NativeAdrenoGpuPublished'''.replace(" \n", "\n"), '''}

extern "C" void pong_adreno_defer_completed_irq(uint64_t time_us)
{
    if(const auto call=__atomic_load_n(&gCompletionCall,__ATOMIC_ACQUIRE)) {
        __atomic_store_n(&gCompletionIrqUs,time_us,__ATOMIC_RELEASE);
        (void)thread_call_enter(call);
    }
}

class NativeAdrenoGpuPublished''')
replace(pub, '''        const bool tracing = poll.fence && poll.fence <= UINT32_MAX &&
            &thor_switcher_producer_active && thor_switcher_producer_active(mach_absolute_time()) &&
            thorSwitcherGpuCaller();''', '''        const uint64_t trace_now=mach_absolute_time();
        uint64_t touch_age_ns=UINT64_MAX;
        if(gBoTiming && &pong_touch_last_event_time) {
            const uint64_t touch=pong_touch_last_event_time();
            if(touch && trace_now>=touch)absolutetime_to_nanoseconds(trace_now-touch,&touch_age_ns);
        }
        const bool switcher=&thor_switcher_producer_active && thor_switcher_producer_active(trace_now);
        const bool tracing=poll.fence && poll.fence<=UINT32_MAX &&
            (switcher || touch_age_ns<=500ull*NSEC_PER_MSEC) && thorSwitcherGpuCaller();''')
replace(pub, 'IOLog("PONG GPU WAIT V163: pid=%u fence=%llu request_ns=%llu status=0x%x "',
             'IOLog("PONG GPU WAIT V164: pid=%u fence=%llu request_ns=%llu status=0x%x "')
replace(pub, '''                "last_wake_us=%llu irq_gen=%u/%u/%u entry_busy=%u\\n",''',
             '''                "last_wake_us=%llu irq_gen=%u/%u/%u entry_busy=%u retired_before_wait=%u\\n",''')
replace(pub, '''                __atomic_load_n(&gWaitOriginBusy, __ATOMIC_RELAXED));''',
             '''                __atomic_load_n(&gWaitOriginBusy, __ATOMIC_RELAXED),
                trace.retired_before_wait?1u:0u);''')
replace(pub, '''    if(thor && NativeAdrenoStartParallelCacheWorker() && gBoTiming) {''',
'''    unsigned irq_retire=1;
    (void)PE_parse_boot_argn("pong_gpu_irq_retire",&irq_retire,sizeof irq_retire);
    if(thor && irq_retire) {
        const auto call=thread_call_allocate_with_options(retireOnCompletionWorker,nullptr,
            THREAD_CALL_PRIORITY_KERNEL_HIGH,THREAD_CALL_OPTIONS_ONCE);
        __atomic_store_n(&gCompletionCall,call,__ATOMIC_RELEASE);
        if(gBoTiming)IOLog("PONG GPU IRQ RETIRE V164: state=%s\\n",call?"armed":"unavailable");
    }
    if(thor && NativeAdrenoStartParallelCacheWorker() && gBoTiming) {''')

ring = "submit/NativeAdrenoRing.h"
replace(ring, "struct NativeAdrenoWaitTrace {", '''struct NativeAdrenoWaitTrace {
    bool retired_before_wait=false;''')

submit = "submit/NativeAdrenoSubmit.cpp"
replace(submit, '''    if (&thor_switcher_producer_active && &thor_switcher_gpu_fence_record && job.pid > 0 &&
        thor_switcher_producer_active(mach_absolute_time())) {''', '''    const bool switcher=&thor_switcher_producer_active && &thor_switcher_gpu_fence_record &&
        job.pid>0 && thor_switcher_producer_active(mach_absolute_time());
    if (trace || switcher) {''')
replace(submit, '''        const uint64_t timing[]={job.submit_us,cpStart,cpEnd,irqCandidate,observed_us,now,
            queue,execute,acquire_us};
        thor_switcher_gpu_fence_record(static_cast<uint32_t>(job.pid),job.fence,timing);''',
'''        if (switcher) {
            const uint64_t timing[]={job.submit_us,cpStart,cpEnd,irqCandidate,observed_us,now,
                queue,execute,acquire_us};
            thor_switcher_gpu_fence_record(static_cast<uint32_t>(job.pid),job.fence,timing);
        }''')
replace(submit, '''    if(!job) {
        native_adreno_fence_wait[6]''', '''    if(!job) {
        if(clock && clock->wait_trace && ring_->completedFence()>=fence && fence)
            clock->wait_trace->retired_before_wait=true;
        native_adreno_fence_wait[6]''')
replace(submit, '''IOReturn NativeAdrenoSubmit::retireCompleted()
''', '''IOReturn NativeAdrenoSubmit::retireCompleted(const char *origin)
''')
replace(submit, '''        const IOReturn status=release(job,"sweep");''', '''        const IOReturn status=release(job,origin);''')
replace("submit/NativeAdrenoSubmit.h", "    IOReturn retireCompleted();",
    '    IOReturn retireCompleted(const char *origin="sweep");')

patch = []
before_hashes = {}
after_hashes = {}
for name, data in changed.items():
    before = (source / name).read_bytes()
    patch.extend(difflib.unified_diff(before.decode().splitlines(keepends=True),
                                     data.splitlines(keepends=True), f"a/{name}", f"b/{name}"))
    before_hashes[name] = hashlib.sha256(before).hexdigest()
    after_hashes[name] = hashlib.sha256(data.encode()).hexdigest()
(out / "gpu164-deferred-retire.patch").write_text("".join(patch))
(out / "source-hashes.json").write_text(json.dumps({"before":before_hashes,"after":after_hashes},indent=2)+chr(10))
