#!/opt/homebrew/bin/python3.13
from pathlib import Path
import difflib
import hashlib
import json
import sys

base, stage = map(Path, sys.argv[1:])
root = base / "device/drivers/PongAdreno"
files = (
    "PongAdrenoCp.cpp",
    "submit/NativeAdrenoRing.h",
    "submit/NativeAdrenoRing.cpp",
    "submit/NativeAdrenoSubmit.h",
    "submit/NativeAdrenoSubmit.cpp",
    "submit/NativeAdrenoPublish.cpp",
)
old = {name: (root / name).read_text() for name in files}
source = old.copy()

def change(name, a, b):
    old_count = source[name].count(a)
    if old_count != 1:
        raise SystemExit(f"{name}: expected one patch site, got {old_count}")
    source[name] = source[name].replace(a, b, 1)

change("PongAdrenoCp.cpp", '''
extern "C" uint64_t pong_adreno_first_fence_irq_us(uint64_t from,uint64_t through)
''', '''
#if PONG_GUEST_22H374
/* Count the same IRQ generation that the blocking wait samples. This is a
 * wake diagnostic, not an assertion that the IRQ belongs to a given fence. */
extern "C" uint32_t pong_adreno_irq_generation(void)
{
    return gpu ? __atomic_load_n(&gpu->irq_count, __ATOMIC_ACQUIRE) : 0;
}
#endif

extern "C" uint64_t pong_adreno_first_fence_irq_us(uint64_t from,uint64_t through)
''')
change("submit/NativeAdrenoRing.h", '''struct NativeAdrenoRingClock {
''', '''/* Optional stack-local diagnostic for one external WaitFence call. All
 * timestamps are in the board clock's monotonic microseconds. */
struct NativeAdrenoWaitTrace {
    uint64_t first_read_us=0, qualified_us=0, acquire_begin_us=0, acquire_end_us=0;
    uint64_t cp_end_est_us=0, irq_candidate_us=0;
    uint32_t first_value=0, qualified_value=0;
};
struct NativeAdrenoRingClock {
''')
change("submit/NativeAdrenoRing.h", '''    bool (*idle_if_fence_pending)(void *,uint32_t)=nullptr;
''', '''    bool (*idle_if_fence_pending)(void *,uint32_t)=nullptr;
    NativeAdrenoWaitTrace *wait_trace=nullptr;
''')
change("submit/NativeAdrenoRing.cpp", '''NativeAdrenoRingFence NativeAdrenoRing::observeFence(uint32_t fence,
''', '''#if PONG_GUEST_22H374
static void recordWaitRead(const NativeAdrenoRingClock *clock, uint32_t target, uint32_t value)
{
    if (!clock || !clock->wait_trace || !clock->now_us) return;
    auto &trace = *clock->wait_trace;
    if (!trace.first_read_us || (value >= target && !trace.qualified_us)) {
        const uint64_t now = clock->now_us(clock->cookie);
        if (!trace.first_read_us) {
            trace.first_read_us = now;
            trace.first_value = value;
        }
        if (value >= target && !trace.qualified_us) {
            trace.qualified_us = now;
            trace.qualified_value = value;
        }
    }
}
#endif

NativeAdrenoRingFence NativeAdrenoRing::observeFence(uint32_t fence,
''')
change("submit/NativeAdrenoRing.cpp", '''        if(value>seqno_) {poison();return NativeAdrenoRingFencePoisoned;}
        if(value>=fence)return NativeAdrenoRingFenceComplete;''','''        if(value>seqno_) {poison();return NativeAdrenoRingFencePoisoned;}
#if PONG_GUEST_22H374
        recordWaitRead(clock, fence, value);
#endif
        if(value>=fence)return NativeAdrenoRingFenceComplete;''')
change("submit/NativeAdrenoRing.cpp", '''        if(value>=fence) {if(value>seqno_) {poison();return NativeAdrenoRingFencePoisoned;}completed_=value;''','''#if PONG_GUEST_22H374
        if (value <= seqno_) recordWaitRead(clock, fence, value);
#endif
        if(value>=fence) {if(value>seqno_) {poison();return NativeAdrenoRingFencePoisoned;}completed_=value;''')
change("submit/NativeAdrenoSubmit.h", '''    IOReturn release(Job &,const char *origin);
''', '''    IOReturn release(Job &,const char *origin,NativeAdrenoWaitTrace *trace=nullptr);
''')
change("submit/NativeAdrenoSubmit.cpp", '''IOReturn NativeAdrenoSubmit::release(Job &job,const char *origin)
''', '''IOReturn NativeAdrenoSubmit::release(Job &job,const char *origin,NativeAdrenoWaitTrace *trace)
''')
change("submit/NativeAdrenoSubmit.cpp", '''        const uint64_t timing[]={job.submit_us,cpStart,cpEnd,irqCandidate,observed_us,now,
''', '''        if (trace) {
            trace->cp_end_est_us = cpEnd;
            trace->irq_candidate_us = irqCandidate;
        }
        const uint64_t timing[]={job.submit_us,cpStart,cpEnd,irqCandidate,observed_us,now,
''')
change("submit/NativeAdrenoSubmit.cpp", '''#endif
    gpuTraceEvent(GpuTraceRetire,job.pid,job.fence,job.queue,0,job.submit_us,start,end,end>start,0);
''', '''#endif
    if (trace) {
        trace->acquire_begin_us = acquire_began;
        trace->acquire_end_us = now;
    }
    gpuTraceEvent(GpuTraceRetire,job.pid,job.fence,job.queue,0,job.submit_us,start,end,end>start,0);
''')
change("submit/NativeAdrenoSubmit.cpp", '''    IOReturn status=release(*job,"wait");
''', '''    IOReturn status=release(*job,"wait",clock ? clock->wait_trace : nullptr);
''')
change("submit/NativeAdrenoPublish.cpp", '''extern "C" {volatile uint64_t native_adreno_wait_outer[4];}
''', '''#if PONG_GUEST_22H374
extern "C" uint32_t pong_adreno_irq_generation(void);

/* Earliest entry sampled since the switcher trace was armed. Zero-time
 * collectors and actual blocking requests are separate. Per-fence slots
 * use a try-lock so this diagnostic never blocks a waiter. A collision,
 * or a request starting before the armed window, may leave an entry absent. */
struct WaitOrigin {
    unsigned busy=0;
    uint32_t pid=0, fence=0;
    uint64_t poll_us=0, block_us=0;
};
static WaitOrigin gWaitOrigins[256]{};
static uint32_t gWaitOriginBusy=0;

static WaitOrigin waitOrigin(uint32_t pid, uint32_t fence, uint64_t entry, bool blocking)
{
    auto &origin = gWaitOrigins[fence % (sizeof(gWaitOrigins) / sizeof(gWaitOrigins[0]))];
    unsigned expected = 0;
    if (!__atomic_compare_exchange_n(&origin.busy, &expected, 1, false,
        __ATOMIC_ACQUIRE, __ATOMIC_RELAXED)) {
        __atomic_fetch_add(&gWaitOriginBusy, 1, __ATOMIC_RELAXED);
        return {};
    }
    if (origin.pid != pid || origin.fence != fence) {
        origin.pid = pid;
        origin.fence = fence;
        origin.poll_us = origin.block_us = 0;
    }
    auto &first = blocking ? origin.block_us : origin.poll_us;
    if (entry && (!first || entry < first)) first = entry;
    WaitOrigin result{};
    result.poll_us = origin.poll_us;
    result.block_us = origin.block_us;
    __atomic_store_n(&origin.busy, 0, __ATOMIC_RELEASE);
    return result;
}
#endif

extern "C" {volatile uint64_t native_adreno_wait_outer[4];}
''')
change("submit/NativeAdrenoPublish.cpp", '''        const uint64_t began=g.clock.now_us(g.clock.cookie);
        poll.timeout_ns=0;''','''        const uint64_t began=g.clock.now_us(g.clock.cookie);
        const NativeAdrenoRingClock *wait_clock = &g.clock;
#if PONG_GUEST_22H374
        NativeAdrenoRingClock traced_clock = g.clock;
        NativeAdrenoWaitTrace trace{};
        const uint64_t requested_ns = poll.timeout_ns;
        const bool tracing = poll.fence && poll.fence <= UINT32_MAX &&
            &thor_switcher_producer_active && thor_switcher_producer_active(mach_absolute_time()) &&
            thorSwitcherGpuCaller();
        uint32_t trace_pid = 0, irq_entry = 0, irq_after_wake = 0;
        uint64_t first_gate_us = 0, final_gate_us = 0, last_wake_us = 0, return_us = 0;
        WaitOrigin origins{};
        if (tracing) {
            trace_pid = static_cast<uint32_t>(proc_selfpid());
            irq_entry = pong_adreno_irq_generation();
            origins = waitOrigin(trace_pid, static_cast<uint32_t>(poll.fence), began, timeout_us != 0);
            traced_clock.wait_trace = &trace;
            wait_clock = &traced_clock;
        }
#endif
        poll.timeout_ns=0;''')
change("submit/NativeAdrenoPublish.cpp", '''                    const uint64_t elapsed=g.clock.now_us(g.clock.cookie)-sleep_start;
                    if(elapsed>sleep_max)sleep_max=elapsed;''','''                    const uint64_t wake_us=g.clock.now_us(g.clock.cookie);
                    const uint64_t elapsed=wake_us-sleep_start;
#if PONG_GUEST_22H374
                    if (tracing) {
                        last_wake_us = wake_us;
                        irq_after_wake = pong_adreno_irq_generation();
                    }
#endif
                    if(elapsed>sleep_max)sleep_max=elapsed;''')
change("submit/NativeAdrenoPublish.cpp", '''            const uint64_t gate_end=g.clock.now_us(g.clock.cookie);
            if(gate_end-gate_start>gate_max)gate_max=gate_end-gate_start;
            status=connection->live_ && !connection->closing_ && pong_adreno_native_healthy()?
                connection->core_->dispatch(method,&poll,sizeof(poll),output,output_size,&g.clock):kIOReturnNotReady;
''','''            const uint64_t gate_end=g.clock.now_us(g.clock.cookie);
#if PONG_GUEST_22H374
            if (tracing) {
                if (!first_gate_us) first_gate_us = gate_end;
                final_gate_us = gate_end;
            }
#endif
            if(gate_end-gate_start>gate_max)gate_max=gate_end-gate_start;
            status=connection->live_ && !connection->closing_ && pong_adreno_native_healthy()?
                connection->core_->dispatch(method,&poll,sizeof(poll),output,output_size,wait_clock):kIOReturnNotReady;
''')
change("submit/NativeAdrenoPublish.cpp", '''            waited=dispatch_end-began;
            if(status!=kIOReturnTimeout || waited>=timeout_us)break;
            native_adreno_wait_outer[2]=native_adreno_wait_outer[2]+1;
            if(!g.clock.idle || g.clock.idle(g.clock.cookie))break;
        }
        native_adreno_wait_outer[0]''','''            waited=dispatch_end-began;
#if PONG_GUEST_22H374
            if (tracing) return_us = dispatch_end;
#endif
            if(status!=kIOReturnTimeout || waited>=timeout_us)break;
            native_adreno_wait_outer[2]=native_adreno_wait_outer[2]+1;
            if(!g.clock.idle || g.clock.idle(g.clock.cookie))break;
#if PONG_GUEST_22H374
            if (tracing) {
                last_wake_us = g.clock.now_us(g.clock.cookie);
                irq_after_wake = pong_adreno_irq_generation();
            }
#endif
        }
#if PONG_GUEST_22H374
        /* Print only selected wait calls, outside the device gate. CP
         * completion and the unkeyed IRQ candidate are separate fields. */
        const bool slow_observe = trace.cp_end_est_us &&
            trace.qualified_us >= trace.cp_end_est_us &&
            trace.qualified_us - trace.cp_end_est_us >= 8000;
        static unsigned detail_count;
        if (tracing && (slow_observe || waited >= 8000) && BoTiming::take(detail_count, 48)) {
            const uint32_t irq_exit = pong_adreno_irq_generation();
            IOLog("PONG GPU WAIT V163: pid=%u fence=%llu request_ns=%llu status=0x%x "
                "first_poll_us=%llu first_block_us=%llu entry_us=%llu first_gate_us=%llu final_gate_us=%llu "
                "first_read_us=%llu first_value=%u qualified_us=%llu qualified_value=%u "
                "acquire_us=%llu/%llu dispatch_return_us=%llu cp_end_est_us=%llu irq_candidate_us=%llu "
                "last_wake_us=%llu irq_gen=%u/%u/%u entry_busy=%u\\n",
                trace_pid, static_cast<unsigned long long>(poll.fence),
                static_cast<unsigned long long>(requested_ns), static_cast<unsigned>(status),
                static_cast<unsigned long long>(origins.poll_us), static_cast<unsigned long long>(origins.block_us),
                static_cast<unsigned long long>(began), static_cast<unsigned long long>(first_gate_us),
                static_cast<unsigned long long>(final_gate_us), static_cast<unsigned long long>(trace.first_read_us),
                trace.first_value, static_cast<unsigned long long>(trace.qualified_us), trace.qualified_value,
                static_cast<unsigned long long>(trace.acquire_begin_us),
                static_cast<unsigned long long>(trace.acquire_end_us), static_cast<unsigned long long>(return_us),
                static_cast<unsigned long long>(trace.cp_end_est_us),
                static_cast<unsigned long long>(trace.irq_candidate_us),
                static_cast<unsigned long long>(last_wake_us), irq_entry, irq_after_wake, irq_exit,
                __atomic_load_n(&gWaitOriginBusy, __ATOMIC_RELAXED));
        }
#endif
        native_adreno_wait_outer[0]''')
diff = []
for name in files:
    diff += difflib.unified_diff(old[name].splitlines(keepends=True), source[name].splitlines(keepends=True), f"a/{name}", f"b/{name}")
(stage / "gpu163-wait-timing.patch").write_text("".join(diff))
for kind, values in (("before",old),("after",source)):
    manifest = {name: hashlib.sha256(value.encode()).hexdigest() for name,value in values.items()}
    (stage / f"{kind}.json").write_text(json.dumps(manifest, indent=2)+"\n")
print("Prepared v163 Adreno diagnostic on exact v162 source")
