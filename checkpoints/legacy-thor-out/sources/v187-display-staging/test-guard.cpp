#include <cstdint>
#include <string>
#include <cassert>
#include <map>
#include <vector>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <set>
using vm_offset_t=uintptr_t;
struct ThorDpuMappings { vm_offset_t gcc=0x1000, clocks=0x2000, mdss=0x40000; };
const unsigned kThorCtlIntfActive=0xf4, kThorCtlFetchActive=0xfc, kThorIntfAutorefresh=0x2b4,kThorIntfFrameCount=0xac;
const unsigned kThorIntfOffset[]={0x36000,0x37000}, kThorSsppOffset[]={0x5000,0x7000};
static ThorDpuMappings mm;
static bool clocksOn=true; static unsigned guardReads; static uint64_t powerEpoch, beforePower, duringPower, stopWrites;
static std::map<vm_offset_t,uint32_t> regs;
static std::vector<vm_offset_t> accesses;
static uint64_t nowUs, touchUs, gThorPresentStamp, gThorFrameEnqueues, gThorFrameWritebacks;
static uint64_t runUntil, triggerAt;
static std::vector<uint64_t> recordTimes; static std::vector<std::string> messages;
static uint64_t mach_absolute_time(){return nowUs;}
static unsigned long long thorSwitcherMicros(uint64_t x){return x;}
static uint64_t pong_touch_last_event_time(){return touchUs;}
static bool thorDpuClocksReady(const ThorDpuMappings&,bool){++guardReads;return clocksOn;}
static uint32_t thorDpuRead(vm_offset_t a){assert(clocksOn);if(nowUs==duringPower && a==mm.mdss+0x16000+0x18)++powerEpoch;accesses.push_back(a);return regs.at(a);}
struct IOService { bool isInactive(){return nowUs>=runUntil;} };
static void IOSleep(unsigned ms){assert(ms==500);nowUs+=ms*1000; if(nowUs==triggerAt)touchUs=nowUs; if(touchUs && nowUs<=stopWrites) ++gThorFrameWritebacks;if(nowUs==beforePower)++powerEpoch;}
static void IOLog(const char *fmt,...){char b[512];va_list a;va_start(a,fmt);int n=vsnprintf(b,sizeof(b),fmt,a);va_end(a);assert(n>0 && n<(int)sizeof(b));recordTimes.push_back(nowUs);messages.emplace_back(b);}
#include "guarded.inc"
int main(){
 const vm_offset_t ctl=mm.mdss+0x16000, intf=mm.mdss+kThorIntfOffset[0];
 regs={{ctl+0xf4,2},{ctl+0xfc,0x30000},{ctl+0x18,0x55},{mm.mdss+0x5014,0xb8000000},{mm.mdss+0x7014,0xb8000000},{intf+0x2b4,0x80000001},{intf+0xac,0xfffffff2},{intf+0x298,0x12340020}};
 ThorScanoutSnapshot s{};
 clocksOn=false;assert(!strcmp(thorScanoutSnapshot(mm,s),"clock-gated") && accesses.empty());
 clocksOn=true;regs[ctl+0xf4]=4;assert(!strcmp(thorScanoutSnapshot(mm,s),"route-changed") && accesses.size()==2);
 accesses.clear();regs[ctl+0xf4]=2;regs[ctl+0xfc]=0;assert(!strcmp(thorScanoutSnapshot(mm,s),"route-changed") && accesses.size()==2);
 accesses.clear();regs[ctl+0xfc]=0x30000;assert(!strcmp(thorScanoutSnapshot(mm,s),"sampled") && accesses.size()==8);assert(s.frame==0xfffffff2 && s.flush==0x55 && s.tear==0x12340020 && s.source[0]==0xb8000000 && s.source[1]==0xb8000000);
 regs[intf+0xac]=1;regs[mm.mdss+0x7014]=0xdead0000;assert(!strcmp(thorScanoutSnapshot(mm,s),"sampled") && s.frame==1 && s.source[1]==0xdead0000);
 IOService display;nowUs=1;touchUs=0;triggerAt=1800000001ULL;runUntil=1810000001ULL;
 stopWrites=triggerAt+2000000;beforePower=triggerAt+500000;duringPower=triggerAt+1000000;
 guardReads=0;accesses.clear();thorObserveScanout(mm,{display,powerEpoch});
 assert(recordTimes.size()==186);
 for(unsigned i=0;i<180;i++)assert(messages[i].find("state=idle-software ")!=std::string::npos);
 for(unsigned i=1;i<181;i++)assert(recordTimes[i]-recordTimes[i-1]==10000000);
 for(unsigned i=181;i<186;i++)assert(recordTimes[i]-recordTimes[i-1]==500000);
 const char* states[]={"sampled","power-change","power-raced","power-change","sampled","no-new-write"};
 for(unsigned i=0;i<6;++i)assert(messages[180+i].find(std::string("state=")+states[i]+" ")!=std::string::npos);
 assert(messages[182].find("frame=0 ")!=std::string::npos);
 assert(recordTimes.back()==triggerAt+2500000);
 assert(guardReads==3 && accesses.size()==24);
 puts("PASS clock gates/routes, real register values and wrap, 30min idle zero MMIO, touch with fresh write, pre/during power change rejected, inactive writer no MMIO, observer teardown");
}
