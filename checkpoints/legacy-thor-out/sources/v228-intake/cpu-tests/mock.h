// Host harness for PongCpuPolicy.h: three fake EPSS domains, fake clocks and idle counters.
#pragma once
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <cassert>
#include <cstdarg>
#include <string>
#include <vector>
#include <algorithm>
#include <array>
using namespace std;
using wait_result_t=int;using thread_t=void*;using kern_return_t=int;
constexpr auto THREAD_NULL=nullptr;constexpr auto THREAD_CONTINUE_NULL=nullptr;
constexpr int KERN_SUCCESS=0,kIOMapAnywhere=1,kIOMapInhibitCache=2;
static uint32_t regs[3][1024],pdmem[1024];static uint64_t idle[8],stamp;
static vector<string> logs;struct End{};
static int policy=-1;static const char *board="thor";
static bool PE_parse_boot_argn(const char*k,void *v,int n){
 if(!strcmp(k,"arp0")){if(!board)return false;strlcpy((char*)v,board,n);return true;}
 assert(!strcmp(k,"pong_cpu_policy"));if(policy<0)return false;*(unsigned*)v=policy;return true;
}
static void IOLog(const char* f,...){char line[512];va_list a;va_start(a,f);vsnprintf(line,sizeof(line),f,a);va_end(a);logs.emplace_back(line);}
extern "C" uint64_t pong_cpu_idle_mach(unsigned c){return idle[c];}
static uint64_t mach_absolute_time(){return stamp;}
constexpr unsigned NSEC_PER_MSEC=1000000;
static void absolutetime_to_nanoseconds(uint64_t ticks,uint64_t *ns){*ns=ticks*10000/192;}
static void clock_interval_to_absolutetime_interval(unsigned n,unsigned scale,uint64_t *ticks){
 assert(scale==NSEC_PER_MSEC);*ticks=uint64_t(n)*19200;
}
static const unsigned mult[]={0,36,48,56,62,71,81,94,100,110,120,130,145,156,157,157};
static unsigned at, interval, horizon=1600;
static vector<unsigned> touches;
static bool (*busyAt)(unsigned t,unsigned c);
static unsigned ceilingRow=0;      // 0: DOMAIN_STATE follows the request; else a fixed row for every domain
static bool followOnRead=true;
static std::vector<std::array<unsigned,6>> samples;
extern "C" uint64_t pong_touch_last_event_time(void){
    unsigned last=0;for(unsigned t:touches){if(t<=at)last=t;}
    return last?uint64_t(last)*19200:0;
}
static void IOSleep(unsigned ms){
    if(ms==3000)return;
    if(ms==500)throw End{};   // the fixed mode of boards without the Thor default
    assert(ms==8||ms==32);
    samples.push_back({at,interval,regs[0][0x320/4],regs[1][0x320/4],regs[2][0x320/4],regs[2][0x30c/4]});
    if(at>=horizon)throw End{};
    for(unsigned t=at;t<at+ms;t++)for(unsigned c=0;c<8;c++)if(!busyAt(t,c))idle[c]+=19200;
    at+=ms;stamp+=ms*19200u;interval=ms;
    if(ceilingRow)for(auto &r:regs)r[0x20/4]=mult[ceilingRow];
    else if(followOnRead)for(auto &r:regs)r[0x20/4]=r[0x320/4]?mult[r[0x320/4]]:16;   // the lowest row reports a nonzero L value, as on the device (633.6 MHz = 33)
}
struct IOMemoryMap {uint32_t *p;uintptr_t getVirtualAddress(){return (uintptr_t)p;}void release(){};};
struct IODeviceMemory {
 IOMemoryMap m;static IODeviceMemory* withRange(uint64_t base,unsigned len){
 static IODeviceMemory d[4];assert(len==4096);
 if(base==0x17d09000){d[3].m.p=pdmem;return d+3;}
 assert(base>=0x17d91000&&base<=0x17d93000&&(base&4095)==0);unsigned i=(base-0x17d91000)/4096;d[i].m.p=regs[i];return d+i;}
 IOMemoryMap* map(int){return &m;}void release(){}
};
static void*current_thread(){return nullptr;}static void thread_terminate(void*){throw End{};}static void thread_block(void*){abort();}
static void (*worker)(void*,int);static int kernel_thread_start(decltype(worker) f,void*,thread_t*t){*t=(void*)1;worker=f;return 0;}static void thread_deallocate(thread_t){}
static void reset(bool latched){
    memset(regs,0,sizeof regs);memset(pdmem,0,sizeof pdmem);for(auto &c:idle)c=0;stamp=0;at=0;interval=0;logs.clear();samples.clear();touches.clear();
    for(auto &r:regs){r[0]=1;
        for(unsigned i=0;i<16;i++)r[0x100/4+i]=(mult[i]?1u<<30:0)|((i>=14||i==3)?1u:4u)<<16|mult[i];
        r[0x320/4]=1;r[0x20/4]=mult[1];r[0x30c/4]=latched?4:0;}
}
static unsigned row(unsigned domain){return regs[domain][0x320/4];}
static void touchesEvery(unsigned from,unsigned to,unsigned step){for(unsigned t=from;t<=to;t+=step)touches.push_back(t);}
static unsigned firstSampleAtRow(unsigned domain,unsigned r){for(auto &s:samples)if(s[2+domain]==r)return s[0];return ~0u;}
static unsigned lastSampleAtRow(unsigned domain,unsigned r){unsigned last=~0u;for(auto &s:samples)if(s[2+domain]==r)last=s[0];return last;}
