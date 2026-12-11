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
static bool clocksOn=true;
static std::map<vm_offset_t,uint32_t> regs;
static std::vector<vm_offset_t> accesses;
static uint64_t nowUs, touchUs, gThorPresentStamp, gThorFrameEnqueues, gThorFrameWritebacks;
static uint64_t runUntil, triggerAt;
static std::vector<uint64_t> recordTimes;
static uint64_t mach_absolute_time(){return nowUs;}
static unsigned long long thorSwitcherMicros(uint64_t x){return x;}
static uint64_t pong_touch_last_event_time(){return touchUs;}
static bool thorDpuClocksReady(const ThorDpuMappings&,bool){return clocksOn;}
static uint32_t thorDpuRead(vm_offset_t a){assert(clocksOn);accesses.push_back(a);return regs.at(a);}
struct IOService { bool isInactive(){return nowUs>=runUntil;} };
static void IOSleep(unsigned ms){assert(ms==500);nowUs+=ms*1000; if(nowUs==triggerAt)touchUs=nowUs;}
static void IOLog(const char *fmt,...){char b[512];va_list a;va_start(a,fmt);int n=vsnprintf(b,sizeof(b),fmt,a);va_end(a);assert(n>0 && n<(int)sizeof(b));recordTimes.push_back(nowUs);}
#include "scanout.inc"
int main(){
 const vm_offset_t ctl=mm.mdss+0x16000, intf=mm.mdss+kThorIntfOffset[0];
 regs={{ctl+0xf4,2},{ctl+0xfc,0x30000},{ctl+0x18,0x55},{mm.mdss+0x5014,0xb8000000},{mm.mdss+0x7014,0xb8000000},{intf+0x2b4,0x80000001},{intf+0xac,0xfffffff2},{intf+0x298,0x12340020}};
 ThorScanoutSnapshot s{};
 clocksOn=false;assert(!strcmp(thorScanoutSnapshot(mm,s),"clock-gated") && accesses.empty());
 clocksOn=true;regs[ctl+0xf4]=4;assert(!strcmp(thorScanoutSnapshot(mm,s),"route-changed") && accesses.size()==2);
 accesses.clear();regs[ctl+0xf4]=2;regs[ctl+0xfc]=0;assert(!strcmp(thorScanoutSnapshot(mm,s),"route-changed") && accesses.size()==2);
 accesses.clear();regs[ctl+0xfc]=0x30000;assert(!strcmp(thorScanoutSnapshot(mm,s),"sampled") && accesses.size()==8);assert(s.frame==0xfffffff2 && s.flush==0x55 && s.tear==0x12340020 && s.source[0]==0xb8000000 && s.source[1]==0xb8000000);
 regs[intf+0xac]=1;regs[mm.mdss+0x7014]=0xdead0000;assert(!strcmp(thorScanoutSnapshot(mm,s),"sampled") && s.frame==1 && s.source[1]==0xdead0000);
 IOService display;nowUs=1;touchUs=0;triggerAt=1800000001ULL;runUntil=1810000001ULL;thorObserveScanout(mm,&display);
 // No expiry at 20 or 30 minutes; switching to burst mode takes at most one tick.
 assert(recordTimes.size()==186);
 for(unsigned i=1;i<181;i++)assert(recordTimes[i]-recordTimes[i-1]==10000000);
 for(unsigned i=181;i<186;i++)assert(recordTimes[i]-recordTimes[i-1]==500000);
 assert(recordTimes.back()==triggerAt+2500000);
 puts("PASS clock gate/no MDSS read, changed route, raw counters/wrap and addresses, idle with later physical input, bounded active rate and observer teardown");
}
