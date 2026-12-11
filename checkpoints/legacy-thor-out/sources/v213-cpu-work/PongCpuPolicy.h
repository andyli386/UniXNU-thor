/* SPDX-License-Identifier: MIT
 * Pong EPSS requests, native LUTs and 4+3+1 topology. Register facts:
 * NothingOSS SM8475 cpufreq-hw; per-core DCVS follows upstream EPSS.
 * pong_cpu_policy=0 disables votes, 1 selects load-based scaling and
 * 2 (default outside Thor) holds the highest allowed non-boost request in each domain.
 * EPSS/LMh still controls actual voltage, frequency and thermal mitigation.
 */
#pragma once
#include <IOKit/IOLib.h>
#include <IOKit/IODeviceMemory.h>
#include <kern/thread.h>
#include <kern/clock.h>
#include <pexpert/pexpert.h>
extern "C" uint64_t pong_cpu_idle_mach(unsigned int);
extern "C" uint64_t pong_touch_last_event_time(void) __attribute__((weak_import));
namespace PongCpuPolicy {
struct TouchVote {
    uint64_t at=0,touch=0;
    unsigned count=0,load=0,prior=0,normal=0,selected=0,readback=0,cap=0,limit=0;
    bool pending=false;
};
struct Domain {
    unsigned first,count,cap_khz;
    IOMemoryMap *map=nullptr;
    volatile uint32_t *regs=nullptr,*pdmem=nullptr;
    unsigned khz[40]{},levels=0,down=0;
    bool live=false;
    TouchVote vote{};
};
static Domain domains[]={{0,4,1804800},{4,3,2496000},{7,1,2995200}};
static IOMemoryMap *pdmem_map;
static unsigned mode=2,started;
static bool thorDemandDefault;
static unsigned thorFirstDown,thorFirstRecovery;
static void stop() __attribute__((noreturn));
static void stop()
{thread_terminate(current_thread());thread_block(THREAD_CONTINUE_NULL);__builtin_unreachable();}
static bool prepare(Domain &d,unsigned index)
{
    auto memory=IODeviceMemory::withRange(0x17d91000ull+index*4096,4096);
    if(!memory)return false;
    d.map=memory->map(kIOMapAnywhere|kIOMapInhibitCache);memory->release();
    if(!d.map)return false;
    d.regs=reinterpret_cast<volatile uint32_t *>(d.map->getVirtualAddress());
    // EPSS must already be enabled by board firmware. Never start a PLL by
    // writing a performance index into a disabled frequency domain.
    if(!(d.regs[0]&1))return false;
    unsigned previous=0;
    for(unsigned i=0;i<40;++i) {
        const uint32_t row=d.regs[(0x100+4*i)/4];
        const unsigned src=row>>30,cores=(row>>16)&15;
        const unsigned khz=src?(row&255)*19200u:300000u;
        if(i && khz==previous)break;
        if(khz<300000 || khz>3200000 || (i && khz<previous))return false;
        previous=khz;
        // DT max_cores=4 in all three frequency domains. Different core
        // counts mark boost rows; preserve their LUT indices but skip them.
        if(cores==4 && khz<=d.cap_khz)d.khz[i]=khz;
        d.levels=i+1;
    }
    const unsigned current=d.regs[0x320/4];
    if(d.levels<2 || current>=d.levels)return false;
    bool usable=false;for(unsigned i=0;i<d.levels;++i)usable|=d.khz[i]!=0;
    if(!usable)return false;
    d.pdmem=reinterpret_cast<volatile uint32_t *>(pdmem_map->getVirtualAddress()+0x804+4*index);
    d.live=true;
    IOLog("Pong CPU: EPSS domain%u CPU%u-%u LUT=%u cap=%u kHz per-core=%u\n",
        index,d.first,d.first+d.count-1,d.levels,d.cap_khz,unsigned(d.regs[0xb0/4]&1));
    return true;
}
static void request(Domain &d,unsigned selected)
{
    // The domain's first PERF_STATE is insufficient in per-core DCVS mode.
    // All offsets remain inside this domain's Pong EPSS window. PDMEM is
    // the matching vendor perf-lock request, not a voltage/thermal override.
    const unsigned count=(d.regs[0xb0/4]&1)?d.count:1;
    bool changed=*d.pdmem!=selected;
    for(unsigned c=0;c<count;++c)changed|=d.regs[0x320/4+c]!=selected;
    if(!changed)return;
    *d.pdmem=selected;
    for(unsigned c=0;c<count;++c)d.regs[0x320/4+c]=selected;
    __asm__ volatile("dsb oshst":::"memory");
}
static unsigned highest(const Domain &d)
{
    unsigned selected=40;
    for(unsigned i=0;i<d.levels;++i)if(d.khz[i])selected=i;
    return selected;
}
static void reportTouchVote(Domain &d)
{
    auto &v=d.vote;
    uint64_t atNs,touchNs;
    absolutetime_to_nanoseconds(v.at,&atNs);
    absolutetime_to_nanoseconds(v.touch,&touchNs);
    IOLog("THOR CPU V213: cpu=%u touch_us=%llu vote_us=%llu age_us=%llu busy=%u "
          "prior_row=%u prior_khz=%u normal_row=%u normal_khz=%u "
          "request_row=%u request_khz=%u readback=%u cap_khz=%u lmh=0x%x\n",
          d.first,(unsigned long long)(touchNs/1000),(unsigned long long)(atNs/1000),
          (unsigned long long)((atNs-touchNs)/1000),v.load,v.prior,d.khz[v.prior],
          v.normal,d.khz[v.normal],v.selected,d.khz[v.selected],v.readback,v.cap,v.limit);
    v.pending=false;
}
static void worker(void *,wait_result_t)
{
    IOSleep(3000);
    auto memory=IODeviceMemory::withRange(0x17d09000,4096);
    if(memory){pdmem_map=memory->map(kIOMapAnywhere|kIOMapInhibitCache);memory->release();}
    if(!pdmem_map){IOLog("Pong CPU: EPSS skipped: PDMEM unavailable\n");stop();}
    unsigned live=0;
    for(unsigned i=0;i<3;++i) {
        Domain &d=domains[i];
        if(prepare(d,i))++live;
        else if(d.map){d.map->release();d.map=nullptr;d.regs=nullptr;}
    }
    if(!live){IOLog("Pong CPU: EPSS skipped: no valid native LUT\n");stop();}
    if(mode==2) {
        for(auto &d:domains)if(d.live) {
            const unsigned selected=highest(d);
            request(d,selected);
            IOLog("Pong CPU: CPU%u-%u fixed request %u kHz (LUT%u), hardware limits retained\n",
                d.first,d.first+d.count-1,d.khz[selected],selected);
        }
        for(;;) {
            // No idle accounting or 32 ms governor in fixed mode. Only
            // restore a lost request; do not clear LMh status or interpret
            // a thermally clamped DOMAIN_STATE sample as a permanent cap.
            IOSleep(500);live=0;
            for(auto &d:domains)if(d.live) {
                if(!(d.regs[0]&1)){d.live=false;continue;}
                request(d,highest(d));++live;
            }
            if(!live)stop();
        }
    }
    uint64_t idle[8];for(unsigned c=0;c<8;++c)idle[c]=pong_cpu_idle_mach(c);
    // A recent input can shorten the ramp on an already saturated domain.
    // Sample the same idle counters at the original cadence and use the LUT/LMh
    // limits below for every vote. Idle domains receive no touch-only votes.
    constexpr unsigned sampleMs=32;
    uint64_t touchWindow=0,receiptSpacing=0;
    if(thorDemandDefault && &pong_touch_last_event_time) {
        clock_interval_to_absolutetime_interval(2*sampleMs,NSEC_PER_MSEC,&touchWindow);
        clock_interval_to_absolutetime_interval(15000,NSEC_PER_MSEC,&receiptSpacing);
    }
    uint64_t stamp=mach_absolute_time();
    for(;;) {
        IOSleep(sampleMs);
        const uint64_t touch=touchWindow ? pong_touch_last_event_time() : 0;
        const uint64_t now=mach_absolute_time(),elapsed=now-stamp;stamp=now;
        if(!elapsed)continue;
        const bool interactive=touch && touch<=now && now-touch<touchWindow;
        unsigned busy[8]{};bool valid[8]{};
        for(unsigned c=0;c<8;++c) {
            const uint64_t value=pong_cpu_idle_mach(c);
            if(value!=UINT64_MAX && idle[c]!=UINT64_MAX && value>=idle[c]) {
                const uint64_t delta=value-idle[c];
                busy[c]=delta>=elapsed?0u:unsigned(100-(delta*100/elapsed));valid[c]=true;
            }
            idle[c]=value;
        }
        for(auto &d:domains)if(d.live) {
            if(d.vote.pending && !interactive)reportTouchVote(d);
            unsigned load=0;bool sampled=false;
            for(unsigned c=d.first;c<d.first+d.count;++c)if(valid[c]) {
                sampled=true;if(busy[c]>load)load=busy[c];
            }
            if(!sampled)continue;
            const unsigned current=d.regs[0x320/4];
            if(current>=d.levels){d.live=false;continue;}
            unsigned freq=d.khz[current];if(!freq)freq=d.cap_khz;
            uint64_t requested=uint64_t(freq)*load*125/10000;
            if(load>=90)requested=interactive ? d.cap_khz : uint64_t(freq)*2;
            unsigned cap=d.cap_khz;
            const unsigned limit=d.regs[0x30c/4];
            if(limit&4) {
                const unsigned hardware=(d.regs[0x20/4]&255)*19200u;
                if(hardware && hardware<cap)cap=hardware;
            }
            unsigned selected=40,last=40;
            for(unsigned i=0;i<d.levels;++i)if(d.khz[i] && d.khz[i]<=cap) {
                last=i;if(d.khz[i]>=requested){selected=i;break;}
            }
            if(selected==40)selected=last;
            if(selected==40){d.down=0;continue;}
            if(selected==current){d.down=0;request(d,selected);continue;}
            if(d.khz[selected]<freq && ++d.down<4)continue;
            d.down=0;
            request(d,selected);
            // Record only a real upward write whose old policy would have
            // selected a strictly lower permitted row. Defer I/O until quiet.
            auto &v=d.vote;
            if(interactive && load>=90 && d.khz[selected]>freq && !v.pending &&
               v.count<8 && (!v.count || now-v.at>=receiptSpacing)) {
                for(unsigned i=0;i<selected;++i) {
                    if(d.khz[i]<uint64_t(freq)*2)continue;
                    v.at=now;v.touch=touch;v.load=load;v.prior=current;
                    v.normal=i;v.selected=selected;v.readback=d.regs[0x320/4];
                    v.cap=cap;v.limit=limit;++v.count;v.pending=true;
                    break;
                }
            }
            if(thorDemandDefault) {
                const unsigned bit=1u << d.first;
                const bool lower=d.khz[selected]<freq;
                const bool firstDown=lower && !(thorFirstDown&bit);
                const bool firstRecovery=!lower && (thorFirstDown&bit) && !(thorFirstRecovery&bit);
                if(firstDown || firstRecovery) {
                    if(firstDown)thorFirstDown|=bit;else thorFirstRecovery|=bit;
                    // PERF_STATE is the hardware request readback. DOMAIN_STATE is
                    // reported raw and must not be mistaken for die temperature.
                    IOLog("THOR CPU V211: cpu=%u event=%s from_khz=%u request_khz=%u row=%u request_readback=%u lmh_status=0x%x domain_state=0x%x\n",
                        d.first,firstDown?"first-down":"first-recovery",freq,d.khz[selected],selected,
                        d.regs[0x320/4],d.regs[0x30c/4],d.regs[0x20/4]);
                }
            }
        }
    }
}
static void start()
{
    if(__atomic_exchange_n(&started,1,__ATOMIC_ACQ_REL))return;
    if(!PE_parse_boot_argn("pong_cpu_policy",&mode,sizeof mode)) {
        char board[16]={};
        if(PE_parse_boot_argn("arp0",board,sizeof board) && !strcmp(board,"thor")) {
            mode=1;
            thorDemandDefault=true;
            IOLog("THOR CPU V211: governor=load source=thor-default sample_ms=32 down_samples=4\n");
        }
    }
    if(!mode)return;
    if(mode>2){IOLog("Pong CPU: invalid pong_cpu_policy=%u; EPSS votes skipped\n",mode);return;}
    thread_t thread=THREAD_NULL;
    kern_return_t result=kernel_thread_start(worker,nullptr,&thread);
    if(result==KERN_SUCCESS)thread_deallocate(thread);
    else IOLog("Pong CPU: optional EPSS worker unavailable %d\n",result);
}
}
