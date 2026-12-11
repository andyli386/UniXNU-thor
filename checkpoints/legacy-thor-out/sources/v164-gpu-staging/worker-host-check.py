from pathlib import Path
import subprocess
import tempfile
stage = Path(__file__).resolve().parent
copy = next(stage.glob("smoke-*/drivers/PongAdreno"))
publish = (copy / "submit/NativeAdrenoPublish.cpp").read_text()
submit = (copy / "submit/NativeAdrenoSubmit.cpp").read_text()
worker = publish[publish.index("static thread_call_t gCompletionCall"):publish.index("static NativeAdrenoClientWindow clientWindow")]
enqueue = publish[publish.index('extern "C" void pong_adreno_defer_completed_irq'):publish.index("class NativeAdrenoGpuPublished")]
retire_began = submit.index("IOReturn NativeAdrenoSubmit::retireCompleted(")
retire = submit[retire_began:submit.index("\n}", retire_began) + 2]
stubs = r'''
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>

using IOReturn = int;
constexpr IOReturn kIOReturnSuccess = 0, kIOReturnNotReady = -1;
enum NativeAdrenoRingFence { NativeAdrenoRingFencePoisoned, NativeAdrenoRingFenceComplete, NativeAdrenoRingFencePending };
struct Ring {
    uint32_t fence = 0;
    uint32_t poisonAt = 0;
    unsigned checks = 0;
    uint32_t completedFence() { return fence; }
    NativeAdrenoRingFence wait(uint32_t observed, void *, unsigned timeout, void *) {
        assert(timeout == 0);
        ++checks;
        if (observed == poisonAt) return NativeAdrenoRingFencePoisoned;
        return observed <= fence ? NativeAdrenoRingFenceComplete : NativeAdrenoRingFencePending;
    }
};

struct Lock {
    bool held = false;
};
static Lock lock;
static bool IOLockTryLock(Lock *lock) {
    if (lock->held) return false;
    lock->held = true;
    return true;
}
static void IOLockUnlock(Lock *lock) {
    assert(lock->held);
    lock->held = false;
}

struct NativeAdrenoSubmit {
    bool attached_ = true;
    bool poisoned_ = false;
    struct Job { bool active; uint32_t fence; } jobs_[8]{};
    Ring *ring_;
    struct { unsigned completed = 0; } stats_;
    unsigned acquired = 0;
    uint32_t failReleaseAt = 0;
    bool poisoned() const { return poisoned_; }
    unsigned outstanding() const {
        unsigned count = 0;
        for (const auto &job : jobs_) if (job.active) ++count;
        return count;
    }
    IOReturn poison() { poisoned_ = true; return -2; }
    IOReturn release(Job &job, const char *origin) {
        assert(lock.held && job.active && job.fence <= ring_->fence);
        assert(std::strcmp(origin, "irq-worker") == 0);
        if (job.fence == failReleaseAt) return poison();
        job.active = false;
        ++acquired;
        return kIOReturnSuccess;
    }
    IOReturn retireCompleted(const char *origin);
};
static Ring ring;
static NativeAdrenoSubmit submit{true, false, {}, &ring, {}, 0, 0};
static uint64_t ticks;
static uint64_t now(void *) { return ++ticks; }
static struct {
    struct { decltype(&now) now_us; void *cookie; } clock{now, nullptr};
    Lock *lock = &::lock;
    Ring *ring = &::ring;
    NativeAdrenoSubmit *submit = &::submit;
} g;
static bool healthy = true;
static bool pong_adreno_native_healthy() { return healthy; }
static unsigned lines = 0;
template <typename... Args> static void IOLog(const char *marker, Args...) {
    assert(!lock.held);
    assert(std::strncmp(marker, "PONG GPU IRQ RETIRE V164:", 24) == 0);
    ++lines;
}
using thread_call_param_t = void *;
struct Call {
    void (*run)(thread_call_param_t, thread_call_param_t);
    bool pending = false;
    unsigned scheduled = 0;
    void drain() {
        assert(pending);
        pending = false;
        run(nullptr, nullptr);
    }
};
using thread_call_t = Call *;
static bool thread_call_enter(Call *call) {
    const bool previous = call->pending;
    if (!previous) ++call->scheduled;
    call->pending = true;
    return previous;
}
'''
test = r'''
int main() {
    Call call{retireOnCompletionWorker};
    pong_adreno_defer_completed_irq(1);
    assert(!call.pending && gCompletionIrqUs == 0);
    gCompletionCall = &call;

    pong_adreno_defer_completed_irq(10);
    pong_adreno_defer_completed_irq(11);
    assert(call.scheduled == 1 && gCompletionIrqUs == 11);
    call.drain();
    assert(ring.checks == 0 && lines == 0);

    submit.jobs_[0] = {true, 1};
    submit.jobs_[1] = {true, 2};
    lock.held = true;
    pong_adreno_defer_completed_irq(12);
    call.drain();
    assert(ring.checks == 0 && lock.held && submit.outstanding() == 2 && gCompletionGateBusy == 1);

    lock.held = false;
    ring.fence = 1;
    pong_adreno_defer_completed_irq(13);
    call.drain();
    assert(!lock.held && submit.acquired == 1 && submit.outstanding() == 1);
    assert(gCompletionPasses == 1 && gCompletionJobs == 1 && lines == 1);

    healthy = false;
    ring.fence = 2;
    pong_adreno_defer_completed_irq(14);
    call.drain();
    assert(!lock.held && submit.acquired == 1 && submit.outstanding() == 1 && lines == 1);

    healthy = true;
    submit.failReleaseAt = 2;
    pong_adreno_defer_completed_irq(15);
    call.drain();
    assert(!lock.held && submit.poisoned() && submit.acquired == 1 && submit.outstanding() == 1);
    assert(gCompletionPasses == 2 && gCompletionJobs == 1 && lines == 2);

    const unsigned checked = ring.checks;
    pong_adreno_defer_completed_irq(16);
    call.drain();
    assert(ring.checks == checked && lines == 2);
    std::puts("V164 extracted worker host smoke PASS");
}
'''
with tempfile.TemporaryDirectory(prefix="gpu164-host-") as folder:
    generated = Path(folder) / "worker.cpp"
    generated.write_text("\n".join((stubs, retire, worker, enqueue, test)))
    exe = generated.with_suffix("")
    subprocess.check_call(["/usr/bin/clang++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined", str(generated), "-o", str(exe)])
    subprocess.check_call([str(exe)])

