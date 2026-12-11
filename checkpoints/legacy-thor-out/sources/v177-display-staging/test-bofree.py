from pathlib import Path
import subprocess
import tempfile

out=Path(__file__).resolve().parent
src=out/'expected/drivers/PongAdreno'
def function(file, anchor):
    body=(src/file).read_text()
    start=body.index(anchor)
    stop=body.index('\n}',start)+2
    return body[start:stop]

pub=(src/'submit/NativeAdrenoPublish.cpp').read_text()
start=pub.index('            const uint64_t began=',pub.index("/* The client's mapped resources"))
stop=pub.index('            if(timing.operation)',start)
production=[
    function('submit/NativeAdrenoSubmit.cpp','bool NativeAdrenoSubmit::rangeOutstanding('),
    function('submit/NativeAdrenoUserClient.cpp','bool NativeAdrenoUserClient::ownRangeOutstanding('),
    function('PongAdrenoCp.cpp','static bool idleIfFencePending('),
]
stubs=r'''
#include <cassert>
#include <cstdint>
#include <cstdio>

constexpr unsigned NativeAdrenoAbiMaxQueues=8;
constexpr int kIOReturnSuccess=0;
constexpr int kIOReturnTimeout=1;
constexpr int kIOReturnNotReady=2;
constexpr int kIOReturnIOError=3;

struct Scenario {
    uint64_t time=100;
    uint32_t completed=6;
    unsigned raw=0, fallback=0, waits=0, registered=0, unlocks=0, sweeps=0;
    uint32_t readFence=0;
    bool gate=true, completeOnUnlock=false, completeOnRead=false, completeOnSleep=false;
    bool closeOnUnlock=false, healthy=true;
    int retireError=0;
} sim;
struct NativeAdrenoSubmit {
    struct Job { uint32_t queue=0, fence=0; bool active=false; };
    Job jobs_[6]{};
    bool rangeOutstanding(uint32_t,uint32_t,uint32_t *oldest=nullptr) const;
    int retireCompleted() {
        assert(sim.gate); ++sim.sweeps;
        if(sim.retireError) return sim.retireError;
        for(auto &job:jobs_)
            if(job.active && job.fence && job.fence<=sim.completed)job.active=false;
        return kIOReturnSuccess;
    }
} submit;
struct NativeAdrenoUserClient {
    bool scoped_=true, used_=false;
    uint32_t queue_base_=16;
    NativeAdrenoSubmit *submit_=&submit;
    bool ownRangeOutstanding(uint32_t *oldest=nullptr) const;
} client;
struct Connection {
    bool live_=true, closing_=false;
    NativeAdrenoUserClient *core_=&client;
} conn;
static void complete(uint32_t fence);
struct Ring {
    bool fencePending(uint32_t fence) {
        assert(!sim.gate);
        sim.readFence=fence;
        const bool pending=fence>sim.completed;
        if(sim.completeOnRead)complete(10);
        return pending;
    }
};
struct GPU { uint32_t irq_count=1; Ring ring; } device, *gpu=&device;
static void complete(uint32_t fence) { sim.completed=fence; ++gpu->irq_count; }
static void idleAfterIrqSnapshot(uint32_t before) {
    assert(!sim.gate); ++sim.registered;
    if(gpu->irq_count != before) return;
    ++sim.waits;
    sim.time+=1000;
    if(sim.completeOnSleep)complete(10);
}
static bool pong_adreno_native_healthy() { return sim.healthy; }
static uint64_t now(void *) { return sim.time; }
static int rawIdle(void *) {
    assert(!sim.gate); ++sim.raw;
    sim.time+=1000;
    if(sim.completeOnSleep)complete(10);
    return 0;
}
static void IOSleep(unsigned ms) {
    assert(!sim.gate && ms==1); ++sim.fallback;
    sim.time+=1000;
    if(sim.completeOnSleep)complete(10);
}
struct Clock { void *cookie=nullptr; uint64_t (*now_us)(void *)=now;
    int (*idle)(void *)=rawIdle; bool (*idle_if_fence_pending)(void *,uint32_t)=nullptr;
};
struct Globals { NativeAdrenoSubmit *submit=&::submit; Clock clock{}; } g;
struct Timing {
    bool unmapped_system=false;
    unsigned drain_passes=0, drain_wake_rechecks=0;
    void lock() { assert(!sim.gate); sim.gate=true; }
    void unlock() {
        assert(sim.gate); sim.gate=false; ++sim.unlocks;
        if(sim.completeOnUnlock)complete(10);
        if(sim.closeOnUnlock)conn.closing_=true;
    }
};
'''
begin=r'''
static int drain(Timing &timing) {
    assert(sim.gate);
    auto *connection=&conn;
    int status=kIOReturnSuccess;
'''
tests=r'''
    assert(sim.gate && timing.drain_passes==sim.sweeps);
    return status;
}
static void reset() {
    sim=Scenario{}; device=GPU{}; g=Globals{}; submit=NativeAdrenoSubmit{};
    client=NativeAdrenoUserClient{}; conn=Connection{};
    submit.jobs_[0]={3,1,true};
    submit.jobs_[1]={21,10,true};
    submit.jobs_[2]={24,30,true};
    submit.jobs_[3]={19,7,true};
    g.clock.idle_if_fence_pending=idleIfFencePending;
}
int main() {
    reset();
    uint32_t oldest=99;
    assert(client.ownRangeOutstanding(&oldest) && oldest==7);
    assert(client.ownRangeOutstanding());
    client.scoped_=false;
    assert(!client.ownRangeOutstanding(&oldest) && oldest==0);
    client.used_=true;
    assert(client.ownRangeOutstanding(&oldest) && oldest==7);
    assert(!submit.rangeOutstanding(8,0,&oldest) && oldest==0);
    submit.jobs_[1].queue=32; submit.jobs_[3].queue=2;
    assert(!client.ownRangeOutstanding(&oldest) && oldest==0);

    // Queue range and zero sentinel survive rollover.
    reset();
    for(auto &job:submit.jobs_)job.active=false;
    submit.jobs_[0]={16,0,true}; submit.jobs_[1]={17,1,true};
    submit.jobs_[2]={18,0xfffffffeu,true}; submit.jobs_[3]={24,0xfffffffdu,true};
    assert(client.ownRangeOutstanding(&oldest) && oldest==0xfffffffeu);
    assert(client.ownRangeOutstanding());
    submit.jobs_[1].active=false;
    submit.jobs_[2].active=false;
    assert(client.ownRangeOutstanding(&oldest) && oldest==0);
    sim.closeOnUnlock=true;
    Timing onlyZero{};
    assert(drain(onlyZero)==kIOReturnNotReady && sim.raw==1 && sim.readFence==0);

    reset(); sim.completeOnUnlock=true;
    Timing already{};
    assert(drain(already)==kIOReturnSuccess && sim.waits==0 && sim.raw==0 && sim.registered==0);
    assert(already.drain_wake_rechecks==1 && sim.readFence==7 && sim.sweeps==2 && sim.time==100);
    assert(!submit.jobs_[1].active && !submit.jobs_[3].active && submit.jobs_[2].active);
    reset(); sim.completeOnUnlock=true; g.clock.idle_if_fence_pending=nullptr;
    Timing legacy{};
    assert(drain(legacy)==kIOReturnSuccess && sim.raw==1 && sim.time==1100 && sim.sweeps==2);

    reset(); sim.completeOnRead=true;
    Timing registration{};
    assert(drain(registration)==kIOReturnSuccess && sim.registered==1 && sim.waits==0);
    assert(sim.readFence==7 && sim.sweeps==2 && registration.drain_wake_rechecks==0);
    reset(); sim.completeOnSleep=true;
    Timing pending{};
    assert(drain(pending)==kIOReturnSuccess && sim.waits==1 && sim.sweeps==2);
    assert(sim.readFence==7 && pending.drain_wake_rechecks==0);

    reset(); sim.completeOnSleep=true; g.clock.idle=nullptr; g.clock.idle_if_fence_pending=nullptr;
    Timing fallback{};
    assert(drain(fallback)==kIOReturnSuccess && sim.fallback==1 && sim.sweeps==2);

    reset(); sim.closeOnUnlock=true;
    Timing close{};
    assert(drain(close)==kIOReturnNotReady && sim.readFence==7 && sim.sweeps==1);
    assert(submit.jobs_[1].active && submit.jobs_[3].active);
    reset(); sim.healthy=false;
    Timing unhealthy{};
    assert(drain(unhealthy)==kIOReturnNotReady && sim.sweeps==1);

    reset();
    Timing deadline{};
    assert(drain(deadline)==kIOReturnTimeout && sim.time==500100 && sim.waits==500);
    assert(sim.unlocks==500 && sim.sweeps==501 && submit.jobs_[3].active);

    reset();
    Timing privatePages{}; privatePages.unmapped_system=true;
    assert(drain(privatePages)==kIOReturnSuccess && sim.sweeps==1 && sim.unlocks==0);
    assert(submit.jobs_[1].active && submit.jobs_[3].active);
    reset(); sim.retireError=kIOReturnIOError;
    Timing error{};
    assert(drain(error)==kIOReturnIOError && sim.sweeps==1 && sim.unlocks==0);
    puts("PASS BoFree guarded-sleep, in-range oldest snapshot, IRQ registration race, pending/legacy fallback, close/fault/timeout, and retained foreign jobs");
}
'''
with tempfile.TemporaryDirectory(dir=out,prefix='test-') as tmp:
    test=Path(tmp)/'test.cpp'
    binary=Path(tmp)/'test'
    test.write_text(stubs+'\n'.join(production)+begin+pub[start:stop]+tests)
    subprocess.run(['/usr/bin/clang++','-arch','arm64','-std=c++17','-Werror','-fsanitize=address,undefined',str(test),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
