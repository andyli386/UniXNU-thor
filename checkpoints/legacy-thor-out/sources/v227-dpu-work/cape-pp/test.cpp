#include <cassert>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <map>
#include <stdexcept>
using vm_offset_t=uint64_t;
struct ThorDpuMappings {vm_offset_t mdss;};
const unsigned kThorIntfOffset[]={0x36000};
const unsigned kThorSsppOffset[]={0x5000,0x7000};
constexpr unsigned kThorCtlIntfActive=0xf4,kThorCtlFetchActive=0xfc,kThorIntfAutorefresh=0x2b4,kThorIntfFrameCount=0xac,kThorRefreshEachTe=0x80000001;
constexpr vm_offset_t base=0x1000000,mdp=base+0x1000,intf=base+0x36000,mux=intf+0x25c,ctl=base+0x16000;
static std::map<vm_offset_t,uint32_t> regs;
static int clockReads,muxReads,total;
static bool race;
bool thorDpuClocksReady(const ThorDpuMappings&,bool){return --clockReads>=0;}
uint32_t thorDpuRead(vm_offset_t addr){
 total++;if(addr==mux && ++muxReads==2 && race)return 0x54321;
 return regs.at(addr);
}
struct ThorDpuPhaseAudit {	struct Phase {
		uint32_t frame, read, writeLine;
		uint32_t revision, mux, doneBank, doneMask, doneLevel, doneEnable;
	};
	static void readPpDone(const ThorDpuMappings &map, vm_offset_t intf, Phase &phase) {
		// The vendor revision register is relative to MDSS; its SDE
		// TOP interrupt bank starts at MDP (+0x1000), not MDSS +0.
		const vm_offset_t mdp = map.mdss + 0x1000;
		constexpr unsigned IntfMux = 0x25c;
		phase.revision = thorDpuRead(map.mdss);
		phase.mux = thorDpuRead(intf + IntfMux);
		phase.doneBank = phase.doneMask = phase.doneLevel = phase.doneEnable = 0;
		// Thor's Cape revision has PP0 on INTF1 and its secondary disconnected.
		// Keep other Cape revisions and routes outside the read-only observation.
		const bool capePp0 = phase.revision == 0x80050000u &&
		    intf == map.mdss + kThorIntfOffset[0] && phase.mux == 0x000f0000u;
		if (!capePp0 && (phase.revision & 0xffff0000u) != 0x80010000u) return;

		// Cape's vendor INTF_MUX selects a primary PP in bits 3:0
		// and uses 0x10000 for split-link PP0/PP1. The two PP_DONE
		// bits for that route share the same interrupt/status bank.
		constexpr uint32_t Selectors = 0x000f000fu;
		const unsigned primary = phase.mux & 0xf;
		const unsigned secondary = (phase.mux >> 16) & 0xf;
		const bool split01 = phase.mux == 0x10000;
		if ((phase.mux & ~Selectors) || primary >= 6 ||
		    (!split01 && secondary != primary && secondary != 0xf)) return;

		// PP0..3 are in INTR bits 8..11; PP4..5 are in INTR2 bits
		// 30..31. A latched level is only a snapshot. Neither register
		// is acknowledged, and no level authorizes buffer retirement.
		const bool highBank = primary >= 4;
		const uint32_t mask = split01 ? (3u << 8) : 1u << (highBank ? 26 + primary : 8 + primary);
		const uint32_t pending = thorDpuRead(mdp + (highBank ? 0x0c : 0x14));
		const uint32_t enabled = thorDpuRead(mdp + (highBank ? 0x08 : 0x10));
		if (thorDpuRead(intf + IntfMux) != phase.mux) return;
		phase.doneBank = highBank ? 2 : 1;
		phase.doneMask = mask;
		phase.doneLevel = pending & mask;
		phase.doneEnable = enabled & mask;
	}
};
struct ThorScanoutSnapshot {
	uint32_t active, fetch, flush, source[2], config, frame, tear;
	ThorDpuPhaseAudit::Phase pp;
	bool ppSample;
};

static const char *
thorScanoutSnapshot(const ThorDpuMappings &map, ThorScanoutSnapshot &s, bool inspectPp)
{
	if (!thorDpuClocksReady(map, false)) return "clock-gated";
	const vm_offset_t ctl = map.mdss + 0x16000;
	s.active = thorDpuRead(ctl + kThorCtlIntfActive);
	s.fetch = thorDpuRead(ctl + kThorCtlFetchActive);
	if (s.active != 0x2 || s.fetch != 0x30000) return "route-changed";

	const vm_offset_t intf = map.mdss + kThorIntfOffset[0];
	s.flush = thorDpuRead(ctl + 0x18);
	s.source[0] = thorDpuRead(map.mdss + kThorSsppOffset[0] + 0x14);
	s.source[1] = thorDpuRead(map.mdss + kThorSsppOffset[1] + 0x14);
	s.config = thorDpuRead(intf + kThorIntfAutorefresh);
	s.frame = thorDpuRead(intf + kThorIntfFrameCount);
	s.tear = thorDpuRead(intf + 0x298);
	if (inspectPp && s.config == kThorRefreshEachTe && thorDpuClocksReady(map, false)) {
		ThorDpuPhaseAudit::readPpDone(map, intf, s.pp);
		s.ppSample = true;
	}
	return "sampled";
}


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
 for (auto rev : {0x80050000u, 0x80050001u, 0x80060000u}) {
  for (auto route : {0x000f0000u, 0x10000u, 0x000f0001u, 0x000f000fu}) {
   reset(route,rev);p={};ThorDpuPhaseAudit::readPpDone(map,intf,p);
   const bool ok=rev==0x80050000u && route==0x000f0000u;
   assert(p.doneMask==(ok?0x100u:0u) && total==(ok?5:2));
   if(ok){assert(p.doneBank==1 && p.doneLevel==0x100 && p.doneEnable==0);}
  }
 }
 reset(0xf0000,0x80050000);race=true;p={};ThorDpuPhaseAudit::readPpDone(map,intf,p);assert(!p.doneMask);
 reset(0xf0000,0x80050000);regs[intf+0x1000+0x25c]=0xf0000;p={};ThorDpuPhaseAudit::readPpDone(map,intf+0x1000,p);assert(!p.doneMask && total==2);
 reset(0xf0000,0x80050000);regs[mdp+0x10]=regs[mdp+0x14]=0;ThorScanoutSnapshot snap={};assert(!strcmp(thorScanoutSnapshot(map,snap,true),"sampled"));assert(snap.ppSample && snap.pp.doneMask==0x100 && snap.pp.doneLevel==0 && snap.pp.doneEnable==0);
 puts("PASS production 8.5 Cape single-PP0 observation, exact mux + revision + INTF1, unknown revision/routes/racing mux, masked and disabled indication");
 puts("PASS PP0/PP1 split, single and upper banks, unsupported/racing mux, revision, inactive route, clocks, autorefresh, exhausted budget and no MMIO writes");
}
