from pathlib import Path
import subprocess
import tempfile

out=Path(__file__).resolve().parent
base=out.parent/'v166-frame-sync/device/drivers/PongAdreno/submit'
updated=out/'smoke/drivers/PongAdreno/submit'
def extract(path,name):
    text=path.read_text()
    start=text.index(name)
    end=text.index('\n}',start)
    return text[start:end+2]

old=extract(base/'NativeAdrenoSubmit.cpp','IOReturn NativeAdrenoSubmit::retireCompleted()').replace('retireCompleted()', 'retireBaseline()')
new=extract(updated/'NativeAdrenoSubmit.cpp','IOReturn NativeAdrenoSubmit::retireCompleted()')
ring=extract(base/'NativeAdrenoRing.cpp','NativeAdrenoRingFence NativeAdrenoRing::wait(')
prefix=r'''
#include <array>
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <iostream>
#include <vector>
using IOReturn=int;
constexpr IOReturn kIOReturnNotReady=1,kIOReturnSuccess=0,kIOReturnIOError=2;
#define PONG_GUEST_22H374 0
enum NativeAdrenoRingFence {NativeAdrenoRingFenceComplete=0,NativeAdrenoRingFenceTimeout,NativeAdrenoRingFencePoisoned,NativeAdrenoRingFenceArgument};
struct NativeAdrenoRingClock { void *cookie; uint64_t (*now_us)(void *); int (*idle)(void *); };
struct NativeAdrenoRing {
    struct Cache {void *cookie; int (*acquire)(void *,volatile uint32_t *,size_t);};
    unsigned reads=0;
    uint32_t raw[2]{},hardware=0;
    bool injectedFailure=false;
    Cache cache_{this,[](void *context,volatile uint32_t *fence,size_t bytes) -> int {
        auto *ring=static_cast<NativeAdrenoRing *>(context);
        assert(fence==ring->raw && bytes==4096);
        ++ring->reads;
        fence[1]=ring->hardware;
        return ring->injectedFailure;
    }};
    bool attached_=true,poisoned_=false;
    uint32_t seqno_=100,completed_=0;
    volatile uint32_t *fence_=raw;
    size_t fence_bytes_=4096;
    IOReturn poison() {poisoned_=true;return kIOReturnIOError;}
    NativeAdrenoRingFence wait(uint32_t,const NativeAdrenoRingClock *,uint32_t,uint32_t *);
};
struct NativeAdrenoSubmit {
    struct Job { bool active=false; uint32_t fence=0; unsigned window=0;};
    std::array<Job,8> jobs_{};
    NativeAdrenoRing model;
    NativeAdrenoRing *ring_=&model;
    bool attached_=true,poisoned_=false;
    uint64_t retire_sweep_reads_=0,retire_sweep_slots_=0;
    struct {unsigned completed=0;} stats_;
    std::array<uint32_t,4> acquired{};
    std::vector<uint32_t> releases;
    unsigned walks=0;
    uint32_t completeDuringRelease=0,failJob=0;
    void put(unsigned slot,uint32_t fence,unsigned window=0) {jobs_[slot]={true,fence,window};}
    IOReturn poison(){poisoned_=true;return kIOReturnIOError;}
    IOReturn release(Job &job,const char *) {
        assert(job.active && job.fence<=model.completed_);
        if(job.fence==failJob)return poison();
        if(acquired[job.window]!=model.completed_) {
            ++walks;
            acquired[job.window]=model.completed_;
        }
        releases.push_back(job.fence);
        job.active=false;
        if(completeDuringRelease) model.hardware=completeDuringRelease;
        return kIOReturnSuccess;
    }
    IOReturn retireCompleted();
    IOReturn retireBaseline();
};
'''
tests=r'''
int main()
{
    {
        NativeAdrenoSubmit before, after;
        // Ring completion is monotonic, but job slots need not be ordered.
        for (auto *s:{&before,&after}) {
            s->put(0,18);s->put(2,15);s->put(4,17,1);s->put(7,16);
            s->model.hardware=18;
        }
        assert(before.retireBaseline()==0 && after.retireCompleted()==0);
        assert(before.releases==after.releases);
        assert((after.releases==std::vector<uint32_t>{18,15,17,16}));
        assert(before.walks==2 && after.walks==2);
        assert(before.model.reads==4 && after.model.reads==1);
        assert(after.retire_sweep_reads_==1 && after.retire_sweep_slots_==4);
        assert(after.retireCompleted()==0 && after.model.reads==1);
    }
    {
        NativeAdrenoSubmit after;
        for (unsigned slot=0;slot<8;++slot)after.put(slot,slot+2);
        after.model.hardware=1;
        assert(after.retireCompleted()==0 && after.stats_.completed==0);
        assert(after.model.reads==1 && after.retire_sweep_slots_==8);
        after.model.hardware=3;
        assert(after.retireCompleted()==0 && after.stats_.completed==2);
        assert(after.model.reads==2 && after.retire_sweep_slots_==16);
    }
    {
        NativeAdrenoSubmit before, after;
        for (auto *s:{&before,&after}) {
            s->put(0,5);s->put(1,6);s->put(2,7);
            s->model.hardware=6;
            s->completeDuringRelease=7;
        }
        assert(before.retireBaseline()==0 && after.retireCompleted()==0);
        assert(before.stats_.completed==3 && before.walks==2);
        assert(after.stats_.completed==2 && after.walks==1);
        assert(after.jobs_[2].active && after.model.completed_==6);
        assert(after.retireCompleted()==0 && after.stats_.completed==3);
        assert(!after.jobs_[2].active && after.model.completed_==7 && after.walks==2);
        assert(after.model.reads==2);
    }
    {
        NativeAdrenoSubmit after;
        after.put(0,5);
        after.model.hardware=101; // out-of-range CP timestamp may not retire work
        assert(after.retireCompleted()==kIOReturnIOError);
        assert(after.poisoned_ && after.model.poisoned_ && after.jobs_[0].active);
    }
    {
        NativeAdrenoSubmit after;
        after.put(0,5);
        after.model.hardware=5;
        after.model.injectedFailure=true;
        assert(after.retireCompleted()==kIOReturnIOError);
        assert(after.poisoned_ && after.model.poisoned_ && after.jobs_[0].active);
    }
    {
        NativeAdrenoSubmit after;
        after.put(0,5);after.put(1,6);after.put(2,7);
        after.model.hardware=7;
        after.failJob=6;
        assert(after.retireCompleted()==kIOReturnIOError);
        assert(after.poisoned_ && !after.jobs_[0].active && after.jobs_[1].active && after.jobs_[2].active);
        assert(after.stats_.completed==1 && after.model.reads==1);
    }
    {
        NativeAdrenoSubmit after;
        after.put(0,0);after.put(1,5);
        after.model.hardware=5;
        assert(after.retireCompleted()==0);
        assert(after.jobs_[0].active && !after.jobs_[1].active);
    }
    std::cout<<"PASS actual sweep and ring poll: slot ordering, fixed watermark, no extra CMO walk, lazy pending, and errors\n";
}
'''
with tempfile.TemporaryDirectory(dir=out) as temporary:
    work=Path(temporary)
    source=work/'test.cpp'
    binary=work/'test'
    source.write_text('\n'.join([prefix,ring,old,new,tests]))
    subprocess.run(['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror','-O1',
                    '-fsanitize=address,undefined',str(source),'-o',str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
