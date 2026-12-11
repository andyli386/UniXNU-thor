#include <array>

#pragma once
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include <cassert>
#include <cstdarg>
#include <string>
#include <vector>
using namespace std;
using wait_result_t=int;using thread_t=void*;using kern_return_t=int;
constexpr auto THREAD_NULL=nullptr;constexpr auto THREAD_CONTINUE_NULL=nullptr;
constexpr int KERN_SUCCESS=0,kIOMapAnywhere=1,kIOMapInhibitCache=2;
static uint32_t regs[3][1024],pdmem[1024];static uint64_t idle[8],stamp;
static unsigned ticks, fixedChecks;static bool hwClamp, invalid, checkGovernor;
static vector<string> logs;
struct End{};
static int policy=-1;static const char *board="thor";
static bool PE_parse_boot_argn(const char*k,void *v,int n){
 if(!strcmp(k,"arp0")){if(!board)return false;strlcpy((char*)v,board,n);return true;}
 assert(!strcmp(k,"pong_cpu_policy"));if(policy<0)return false;*(unsigned*)v=policy;return true;
}
static void IOLog(const char* f,...){char line[512];va_list a;va_start(a,f);vsnprintf(line,sizeof(line),f,a);va_end(a);logs.emplace_back(line);}
extern "C" uint64_t pong_cpu_idle_mach(unsigned c){return invalid?UINT64_MAX:idle[c];}
static uint64_t mach_absolute_time(){return stamp;}

constexpr unsigned NSEC_PER_MSEC=1000000;
static void absolutetime_to_nanoseconds(uint64_t ticks,uint64_t *ns){*ns=ticks*10000/192;}
static void clock_interval_to_absolutetime_interval(unsigned n,unsigned scale,uint64_t *ticks){
 assert(scale==NSEC_PER_MSEC);*ticks=uint64_t(n)*19200;
}

#include <algorithm>
#include <map>
static unsigned at, interval, edge=256;
static unsigned rowAtTick[3], was[3];
static const char *scenario;
static std::vector<std::array<unsigned,6>> samples;
static unsigned cycle=0;
static bool sc(const char *n){return !strcmp(scenario,n);}
#ifndef OMIT_PROVIDER
extern "C" uint64_t pong_touch_last_event_time(void){
    if(sc("no-touch"))return 0;
    if(sc("future"))return stamp+1;
    if(sc("repeated") && at>=256)return (256+(at-256)/640*640)*19200ull;
    return at>=edge?uint64_t(edge)*19200:0;
}
#endif
static bool loadCPU(unsigned t,unsigned c){
    if(sc("thermal")||sc("equal")||sc("above")||sc("zero")||sc("unknown-irq"))return c==7;
    if(sc("idle"))return false;
    if(sc("uniform"))return true;
    unsigned origin=sc("repeated") && t>=256?(256+(t-256)/640*640):256;
    if(sc("late") || sc("capped") || sc("percore") || sc("repeated") || sc("migrate"))
        return (c==4 || (c==5 && sc("migrate"))) && t>=origin+96 && t<origin+224 &&
               (!sc("migrate") || c==4+(t/16)%2);
    return c==4 && t>=origin && t<origin+400;
}
static void IOSleep(unsigned ms){
    if(ms==3000)return;
    if(ms==500){fixedChecks++;throw End{};}
    assert(ms==8||ms==32);
    if(at) samples.push_back({at,interval,regs[0][0x320/4],regs[1][0x320/4],regs[2][0x320/4],regs[2][0x30c/4]});
    if(at>=(sc("repeated")?640*60:960))throw End{};
    for(unsigned t=at;t<at+ms;t++) {
        for(unsigned c=0;c<8;c++)if(!loadCPU(t,c))idle[c]+=19200;
    }
    at+=ms;stamp+=ms*19200u;interval=ms;
    if(sc("equal")||sc("above")||sc("zero")||sc("unknown-irq")) {
        unsigned xo[]={0,36,48,56,62,71,81,94,100,110,120,130,145,156,157,157};
        regs[2][0x30c/4]=sc("unknown-irq")?1:4;
        regs[2][0x20/4]=sc("zero")?0:sc("above")?200:xo[regs[2][0x320/4]];
    }
    if(sc("thermal") && at>=288 && at<416){regs[2][0x30c/4]=4;regs[2][0x20/4]=100;}
    else if(sc("thermal")){regs[2][0x30c/4]=0;regs[2][0x20/4]=0;}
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
