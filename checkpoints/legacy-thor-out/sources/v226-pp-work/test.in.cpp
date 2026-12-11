#include <cassert>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <map>
#include <stdexcept>
using vm_offset_t=uint64_t;
struct ThorDpuMappings {vm_offset_t mdss;};
const unsigned kThorIntfOffset[]={0x6a000};
const unsigned kThorSsppOffset[]={0x5000,0x7000};
constexpr unsigned kThorCtlIntfActive=12,kThorCtlFetchActive=16,kThorIntfAutorefresh=0x2c0,kThorIntfFrameCount=0x2b8,kThorRefreshEachTe=0x80000001;
constexpr vm_offset_t base=0x1000000,mdp=base+0x1000,intf=base+0x6a000,mux=intf+0x25c,ctl=base+0x16000;
static std::map<vm_offset_t,uint32_t> regs;
static int clockReads,muxReads,total;
static bool race;
bool thorDpuClocksReady(const ThorDpuMappings&,bool){return --clockReads>=0;}
uint32_t thorDpuRead(vm_offset_t addr){
 total++;if(addr==mux && ++muxReads==2 && race)return 0x54321;
 return regs.at(addr);
}
struct ThorDpuPhaseAudit {TYPES_METHOD};
OBSERVER_METHOD
void reset(uint32_t route,uint32_t rev=0x80010001){
 regs={{base,rev},{mux,route},{mdp+0x14,0x155},{mdp+0x10,0x2aa},{mdp+0xc,0x80000000},{mdp+8,0x40000000},
       {ctl+kThorCtlIntfActive,2},{ctl+kThorCtlFetchActive,0x30000},{ctl+0x18,0},{base+0x5014,0xb8000000},{base+0x7014,0xb8000000},
       {intf+kThorIntfAutorefresh,kThorRefreshEachTe},{intf+kThorIntfFrameCount,1234},{intf+0x298,77}};
 clockReads=3;muxReads=total=0;race=false;
}
int main(){ThorDpuMappings map{base};ThorDpuPhaseAudit::Phase p;
 const struct {unsigned mux,bank,mask;} routes[]={{0,1,0x100},{0x10000,1,0x300},{0x00020002,1,0x400},{0xf0003,1,0x800},{0x40004,2,0x40000000},{0xf0005,2,0x80000000},{0x30001,0,0},{0xf0007,0,0},{0x10010,0,0}};
 for(const auto& v:routes){reset(v.mux);p={};ThorDpuPhaseAudit::readPpDone(map,intf,p);
  assert(p.doneBank==v.bank && p.doneMask==v.mask);
  assert(p.doneLevel==((v.bank==2?0x80000000:0x155)&v.mask));
  assert(p.doneEnable==((v.bank==2?0x40000000:0x2aa)&v.mask));
  assert(total==(v.bank?5:2));}
 reset(0x10000);race=true;p={};ThorDpuPhaseAudit::readPpDone(map,intf,p);assert(p.doneMask==0);
 reset(0x10000,0x80000001);p={};ThorDpuPhaseAudit::readPpDone(map,intf,p);assert(p.doneMask==0 && total==2);
 for(int scenario=0;scenario<6;scenario++){reset(0x10000);ThorScanoutSnapshot o={};
  if(scenario==1)clockReads=0;
  if(scenario==2)regs[ctl+kThorCtlIntfActive]=0;
  if(scenario==3)regs[intf+kThorIntfAutorefresh]=3;
  if(scenario==4)clockReads=1;
  const char*state=thorScanoutSnapshot(map,o,scenario!=5);
  assert(o.ppSample==(scenario==0));
  assert(muxReads==(scenario==0?2:0));
  assert(!strcmp(state,scenario==1?"clock-gated":scenario==2?"route-changed":"sampled"));
  if(!scenario)assert(o.pp.doneMask==0x300 && o.pp.doneLevel==0x100 && o.pp.doneEnable==0x200);}
 puts("PASS PP0/PP1 split, single and upper banks, unsupported/racing mux, revision, inactive route, clocks, autorefresh, exhausted budget and no MMIO writes");
}
