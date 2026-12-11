"""Assemble Thor's PongWifiPlatform.cpp from Pong's board driver.

Unchanged functions are copied by line range from the upstream file (so they stay
byte-identical to the code Pong runs). The replaced regions carry the zizhan
(MIX Fold 2) repairs and Thor's own firmware source and start modes.
"""
import sys
from pathlib import Path

pong = Path(sys.argv[1]).read_text().split('\n')
assert len(pong) >= 605, len(pong)
out = Path(sys.argv[2])


def lines(a, b):
    """1-based inclusive range of the upstream file, with sanity anchors."""
    first, last = pong[a - 1], pong[b - 1]
    assert first.lstrip().startswith(anchors[(a, b)][0]), (a, first)
    assert last.rstrip().endswith(anchors[(a, b)][1]), (b, last)
    return '\n'.join(pong[a - 1:b])


anchors = {
    (36, 52): ('extern kmod_info_t', '};'),
    (60, 64): ('uint64_t now()', 'return false;}'),
    (65, 178): ('void pin(', '}'),
    (179, 352): ('bool coldLink()', '}'),
    (378, 396): ('int smmuRead32', 'return 0;}'),
    (472, 491): ('struct Block', 'poll();}'),
    (527, 554): ('int cfgRead', '}'),
}

header = r'''/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Thor / SM8475 QCA6490 PCIe0 cold start: Pong's board driver with the zizhan
 * (MIX Fold 2) dispatcher, DMA and SMMU repairs. Board facts are Thor's own:
 * the live-DT PHY table (identical to Pong's), six WLAN rails (no vdd-wlan-ipa)
 * and the 100 MHz refgen row at index 10. Linux ath11k owns MHI/QMI/radio
 * state. Optional failure leaves boot running; endpoint DMA storage and
 * translation tables stay retained until reset. Firmware is read from the
 * phone's own modem partition at first use instead of an embedded copy. */
#include <IOKit/IOLib.h>
#include <IOKit/IOBufferMemoryDescriptor.h>
#include <IOKit/IODeviceMemory.h>
#include <IOKit/IODeviceTreeSupport.h>
#include <kern/thread.h>
#include <kern/clock.h>
#include <pexpert/pexpert.h>
#include <libkern/c++/OSMetaClass.h>
#include <sys/random.h>
#include "nw_abi.h"
#include "../PongAdreno/ArmSmmu4K/ArmSmmu4KProgram.h"
#include "PongWifiInputs.h"
#include "QcomRpmh.h"
#include "../PongPower/PongPlatformResources.h"
extern "C" {
kern_return_t clear_wait(thread_t, wait_result_t);
int armcpu_spi_attach(uint32_t, bool, void (*)(void *), void *, uint32_t *, uint64_t *);
void pong11_lx_irq_raise_all(void);
void pong_wifi_net_start(const uint8_t mac[6]);
bool pong_wifi_net_prepare(void);
void pong_wifi_net_failed(void);
void pong_wifi_net_diagnostics(void);
bool pong_wifi_net_has_ipv4(void);
int nw_wifi_firmware_error(void);
int nw_wifi_set_ps(int);
void nw_wifi_mhi_state(char *,int);
void PongWifiNetStaticInit(void);
bool pong_ufs_ready(void);
int pong_thor_wifi_firmware(const char *name,void *dst,uint32_t capacity,uint32_t *bytes);
extern volatile uint64_t pong_wifi_progress[3];
}
extern "C" { volatile uint64_t pong_wifi_progress[3]={}; }
extern kmod_info_t g_kernel_kmod_info;'''

globals_new = r'''Window gcc,tlmm,parf,phy,dbi,atu,cfg,bar,smmu,gic,db;
Window pmicCore,pmicConfig,pmicObserver;
unsigned pmicChannels;
IOBufferMemoryDescriptor *arena,*tables,*msiPage;
uint8_t *arenaVa; uint64_t tablePa,msiPa; uint64_t cbOffset;
size_t ArenaBytes=64*1024*1024;
unsigned pcieCap,msiCap; volatile uint32_t stopped,wake; bool dmaOwned,hostMmioReady;
uint64_t initDeadline;
uint32_t wifiMode;      // 1: train the link, read the endpoint and stop; 2: the full driver
uint32_t idleMs=5;      // an idle pass waits this long for the MSI handler or a queued frame
uint32_t raiseMs=20;    // emulated interrupt fallback period in ms; a real MSI raises at once
uint32_t aspmMode=0;    // ASPM L1 stays off until the link has been exercised on this board'''

parents_old = " for(const char *name:parents)if(ok){QcomRpmhResource res={};if(qcom_cmd_db_find(copy,0x20000,name,&res)||!res.level_count){ok=false;break;}unsigned index=0;for(unsigned i=1;i<res.level_count;i++)if(res.levels[i]>res.levels[index])index=i;ok=pong_rpmh_vote(res.address,index);}"
parents_new = r''' // Thor's cnss node asks RPMH_REGULATOR_LEVEL_NOM (256) on both shared parents,
 // the level its live CMD DB corner resolved to in the v224 probe. Vote the
 // lowest row at or above it: the GPU and the modem own these rails as well.
 for(const char *name:parents)if(ok){QcomRpmhResource res={};if(qcom_cmd_db_find(copy,0x20000,name,&res)||!res.level_count){ok=fail("shared CX/MX rail missing in cmd-db");break;}unsigned index=0;bool found=false;for(unsigned i=0;i<res.level_count;i++)if(res.levels[i]>=256){index=i;found=true;break;}
  if(!found)for(unsigned i=1;i<res.level_count;i++)if(res.levels[i]>res.levels[index])index=i;
  ok=pong_rpmh_vote(res.address,index);if(ok)IOLog("PongWifi: %s voted row=%u of %u level=%u\n",name,index,res.level_count,res.levels[index]);}'''

dma_new = r'''IOBufferMemoryDescriptor *buffer(size_t n,uint64_t *pa) {
 auto d=IOBufferMemoryDescriptor::inTaskWithOptions(kernel_task,IOOptionBits(kIODirectionInOut)|IOOptionBits(kIOMemoryPhysicallyContiguous)|IOOptionBits(kIOMemoryMapperNone),n,4096);
 if(!d)return nullptr;IOByteCount span=0;*pa=d->getPhysicalSegment(0,&span,kIOMemoryMapperNone);
 if(!*pa||(*pa&4095)||span<n||*pa+n>(1ull<<36)){d->release();return nullptr;}
 bzero(d->getBytesNoCopy(),n);return d;
}
bool allocateArena() {
 // zizhan: wire ordinary pages and let this SID's native4K SMMU provide the
 // contiguous IOVA extent; the QCA6490 never needs adjacent physical RAM.
 arena=IOBufferMemoryDescriptor::inTaskWithOptions(kernel_task,
  IOOptionBits(kIODirectionInOut)|IOOptionBits(kIOMemoryMapperNone)|IOOptionBits(kIOMapWriteCombineCache),ArenaBytes,4096);
 if(!arena)return fail("WiFi wired DMA arena allocation failed");
 arenaVa=static_cast<uint8_t *>(arena->getBytesNoCopy());
 if(!arenaVa||(reinterpret_cast<uintptr_t>(arenaVa)&4095)||arena->getLength()!=ArenaBytes){arena->release();arena=nullptr;arenaVa=nullptr;return fail("WiFi DMA arena mapping invalid");}
 bzero(arenaVa,ArenaBytes);return true;
}'''

isolation_new = r'''bool isolation() {
 if(!smmu.open(0x15000000,0x100000))return false;
 // WLAN owns SID1c01 directly. UFS and the GPU keep their own banks on this
 // APPSSMMU; the planner below skips every enabled context.
 if(!allocateArena())return false;
 tables=buffer(TableBytes,&tablePa);msiPage=buffer(4096,&msiPa);
 if(!tables||!msiPage)return fail("WiFi SMMU table/MSI allocation failed");
 struct Lease{bool held;Lease():held(pong_smmu_lease_lock()){}~Lease(){if(held)pong_smmu_lease_unlock();}} leaseGuard;
 if(!leaseGuard.held)return false;
 auto plan=planUfsSmmu(0x1c01,Iova,ArenaBytes+4096,[](unsigned o){return smmu.r(o);},78,120);
 if(plan.error)return fail(plan.error);
 ArmSmmu4KConfig bc={32,36,tablePa,(ArenaBytes/4096)+1};
 const size_t capacity=ArenaBytes/4096+1;
 auto ranges=IONewData(ArmSmmu4KRange,capacity);
 if(!ranges)return fail("WiFi DMA span metadata allocation failed");
 size_t count=1;ranges[0]={Iova,msiPa,4096,3,0,2};
 for(size_t off=0;off<ArenaBytes;off+=4096) {
  IOByteCount span=0;const uint64_t pa=arena->getPhysicalSegment(off,&span,kIOMemoryMapperNone);
  if(!pa||(pa&4095)||span<4096||pa>=(1ull<<36)||4096>(1ull<<36)-pa) {
   IODeleteData(ranges,ArmSmmu4KRange,capacity);return fail("WiFi DMA page outside SM8475 output range");
  }
  auto &last=ranges[count-1];
  if(count>1&&last.physical+last.bytes==pa)last.bytes+=4096;
  else ranges[count++]={Iova+4096+off,pa,4096,3,0,2};
 }
 __asm__ volatile("dsb sy":::"memory");
 ArmSmmu4KResult br={};auto tv=static_cast<uint64_t *>(tables->getBytesNoCopy());
 const auto built=ArmSmmu4KBuild(&bc,ranges,count,tv,TableBytes/4096,&br);
 IODeleteData(ranges,ArmSmmu4KRange,capacity);
 if(built!=ArmSmmu4KSuccess)return fail("WiFi native4K page tables failed");
 IOLog("PongWifi: %luMiB wired DMA mapped from %lu spans, %lu native4K table pages\n",(unsigned long)(ArenaBytes>>20),(unsigned long)(count-1),(unsigned long)br.table_pages);

 ArmSmmu4KContextConfig cc={};cc.lower=&bc;cc.lower_tables=&br;cc.id0=smmu.r(0x20);cc.id2=smmu.r(0x28);cc.asid=0x1c01;cc.coherent_walk=1;cc.polled_faults=1;
 // APPSSMMU retains TBI0/TBI1 (TCR2=0x38071). Every admitted WLAN IOVA is an
 // untagged low-32 address, so request that policy explicitly instead of
 // rejecting the real readback or weakening context validation.
 cc.ignore_top_byte=1;
 // APPSSMMU retains ASIDPNE=0, so ASIDs are shared by every bank (zizhan g273
 // reaches activation that way). Refuse this bank while any other enabled
 // stage-1 context already carries the same ASID.
 cc.shared_asid=1;
 const unsigned banks=smmu.r(0x24)&255;
 for(unsigned bank=0;bank<banks;++bank) {
  if(bank==plan.bank)continue;
  const size_t cb=(plan.pages+bank)*4096;
  if(!(smmu.r(cb)&1)||!((smmu.r(0x1000+4*bank)>>16)&3))continue;
  uint64_t ttbr0=0,ttbr1=0;
  if(smmuRead64(nullptr,cb+0x20,&ttbr0)||smmuRead64(nullptr,cb+0x28,&ttbr1))
   return fail("WiFi shared ASID lease read failed");
  if((ttbr0>>48)==cc.asid||(ttbr1>>48)==cc.asid)
   return fail("WiFi shared ASID conflicts with active context");
  IOLog("PongWifi: other enabled SMMU bank=%u asid=%llx\n",bank,(unsigned long long)(ttbr0>>48));
 }
 clean(tv,br.table_pages*4096);__asm__ volatile("dsb sy":::"memory");
 // The native4K primitive verifies the disabled image, synchronizes TLBs, then
 // enables the bank: TCR2/TCR are written before TTBR, as the vendor requires.
 ArmSmmu4KIo io={nullptr,smmu.n,smmuRead32,smmuRead64,smmuWrite32,smmuWrite64,smmuBarrier,1};
 ArmSmmu4KProgramResult programmed={};
 const auto status=ArmSmmu4KProgramDisabledContext(&io,plan.bank,&cc,20000,&programmed);
 if(status!=ArmSmmu4KSuccess) {
  IOLog("PongWifi: SMMU program status=%u bank=%u phase=%u TTBR0=%llx TCR=%x TCR2=%x SCTLR=%x FSR=%x\n",
   unsigned(status),plan.bank,programmed.phase,programmed.readback.ttbr0,programmed.readback.tcr,
   programmed.readback.tcr2,programmed.readback.sctlr,programmed.fault_status);
  return fail("WiFi SMMU context programming failed; SID remains detached");
 }
 cbOffset=programmed.context_offset;
 // zizhan: with EXIDS the valid bit of S2CR is 10 and SMR has none.
 const bool exids=(cc.id0>>8)&1;
 const uint32_t validSmr=exids?0:UINT32_C(1)<<31;
 const uint32_t validS2cr=exids?UINT32_C(1)<<10:0;
 smmu.w(0xc00+4*plan.slot,plan.bank);
 smmu.w(0x800+4*plan.slot,validSmr|0x1c01);
 if(exids)smmu.w(0xc00+4*plan.slot,plan.bank|validS2cr);
 if(smmu.r(0xc00+4*plan.slot)!=(plan.bank|validS2cr)||smmu.r(0x800+4*plan.slot)!=(validSmr|0x1c01))return fail("WiFi SID routing failed");
 dmaOwned=true;log(6,"exclusive SID1c01 native4K DMA and retained MSI landing page established");return true;
}'''

fwget_new = r'''// Firmware is read once from this phone's own modem partition (image/qca6490)
// and kept for the life of the worker. The kernel embeds nothing, so the radio
// always runs the stock files of the installed software.
struct Firmware {char name[48]; uint8_t *data; size_t size;};
constexpr unsigned kFirmwareSlots=12;
Firmware firmware[kFirmwareSlots];
int fwGet(const char *path,const uint8_t **data,size_t *size) {
 const char *name=path;for(const char *p=path;*p;p++)if(*p=='/')name=p+1;
 // Linux WCN6855 hw2 firmware uses the vendor v2 image. Select from the
 // actual TCSR HW major (pci.c uses the same register), never PCI revision.
 if(!strcmp(name,"amss.bin")&&((bar.r(0x224)>>8)&15)==2)name="amss20.bin";
 unsigned slot=0;
 for(;slot<kFirmwareSlots&&firmware[slot].size;++slot)if(!strcmp(firmware[slot].name,name)){*data=firmware[slot].data;*size=firmware[slot].size;return 0;}
 if(slot==kFirmwareSlots)return -1;
 const uint32_t capacity=8*1024*1024;
 auto *bytes=static_cast<uint8_t *>(IOMallocData(capacity));if(!bytes)return -1;
 uint32_t got=0;const int rc=pong_thor_wifi_firmware(name,bytes,capacity,&got);
 if(rc||!got||got>capacity){IOFreeData(bytes,capacity);IOLog("PongWifi: firmware %s unavailable rc=%d bytes=%u\n",name,rc,got);return -1;}
 auto *kept=static_cast<uint8_t *>(IOMallocData(got));
 if(!kept){IOFreeData(bytes,capacity);return -1;}
 memcpy(kept,bytes,got);IOFreeData(bytes,capacity);
 snprintf(firmware[slot].name,sizeof firmware[slot].name,"%s",name);firmware[slot].data=kept;firmware[slot].size=got;
 *data=kept;*size=got;IOLog("PongWifi: firmware %s bytes=%u from the modem partition\n",name,got);return 0;
}'''

worker_new = r'''// ASPM L1 on the live link, root port first and then the QCA6490 (LNKCTL of
// its PCIe capability), as Linux aspm.c orders an L1 enable. Off by default on
// Thor until the link has been exercised.
void enableAspm() {
 const unsigned rcCap=dbi.r(0x7c),epCap=cfg.r(pcieCap+0x0c),rcCtl=dbi.r(0x80),epCtl=cfg.r(pcieCap+0x10);
 const bool l1=((rcCap>>11)&1)&&((epCap>>11)&1);
 if(l1){dbi.w(0x80,(rcCtl&0xfffcu)|2u);cfg.w(pcieCap+0x10,(epCtl&0xfffcu)|2u);}
 IOLog("PongWifi: ASPM L1 %s rc cap %x ctl %x->%x ep cap %x ctl %x->%x\n",l1?"enabled":"SKIP unsupported",
  rcCap,rcCtl&0xffff,dbi.r(0x80)&0xffff,epCap,epCtl&0xffff,cfg.r(pcieCap+0x10)&0xffff);
}
void worker(void *,wait_result_t) {
 // UFS owns another SID on the same APPSSMMU: serialize initial bank lease.
 unsigned n=0;for(;n<180&&!pong_ufs_ready();n++)IOSleep(500);
 if(n==180){fail("UFS prerequisites absent; WiFi skipped");goto done;}
 IOSleep(2000);
 if(!coldLink())goto done;
 IOLog("PongWifi: QCA6490 PCIe link established (mode=%u)\n",wifiMode);
 if(wifiMode==1)goto done;   // link-only: nothing below touches DMA, interrupts or firmware
 if(!isolation())goto done;
 // nw_abi.h requires events before start/step. Early station completion
 // must not be lost while the board is still waiting for its hardware MAC.
 if(!pong_wifi_net_prepare()){fail("network event setup failed");goto done;}
 dbi.w(MsiEnable,0);dbi.w(MsiMask,~0u);dbi.w(MsiStatus,~0u);
 dbi.w(MsiAddressLo,unsigned(Iova+0x40));dbi.w(MsiAddressHi,unsigned((Iova+0x40)>>32));
 parf.w(0x22c,0);parf.w(0x228,ParfMsi0);
 {uint32_t ctl=0;uint64_t route=0;
  if(armcpu_spi_attach(PcieGlobalIntid,false,irq,nullptr,&ctl,&route)){fail("PCIe0 SPI140 MSI receiver attach failed");goto done;}}
 dbi.w(MsiMask,0);dbi.w(MsiEnable,~0u);parf.w(0x22c,ParfMsi0);
 log(6,"DesignWare MSI receiver armed on Thor PCIe0 SPI140");
 blocks[0]={0,uint32_t(ArenaBytes),false};blockCount=1;
 {static const lx_platform platform={now,sleep,poll,log,halt,alloc,freeHeap,dmaAlloc,dmaFree,dmaMap,dmaSync,fwGet};
  static nw_board board;board={const_cast<uint8_t *>(bar.v),0x200000,0x1103,uint16_t(msiCap),800,cfgRead,cfgWrite,msiTarget,mapPhys};
  if(cfgWrite(4,2,6))goto done;
  initDeadline=now()+90000;int r=nw_wifi_start(&platform,&board);if(r){IOLog("PongWifi: ath11k start failed=%d\n",r);goto done;}
 }
 IOLog("PongWifi: ath11k dispatcher running; interrupt fallback %u ms\n",raiseMs);
 {bool net=false,irqSeen=false;uint64_t diagnosticsAt=0,aspmAt=0;for(;;){if(!irqSeen&&__atomic_load_n(&msiArrivals,__ATOMIC_RELAXED)){irqSeen=true;log(6,"QCA6490 MSI delivered by GIC");}poll();int busy=nw_wifi_step();nw_wifi_status st={};nw_wifi_status_get(&st);
   if(!net&&st.channels&&st.state!=NW_STA_OFF&&nw_wifi_stats.stage>=4&&!nw_wifi_stats.last_err){bool valid=false;for(unsigned i=0;i<6;i++)valid|=st.mac[i]!=0;if(valid&&!(st.mac[0]&1)){initDeadline=0;net=true;
     auto chosen=IORegistryEntry::fromPath("/chosen",gIODTPlane);if(chosen){chosen->setProperty("mac-address-wifi0",st.mac,6);chosen->release();}
     void *handle=OSMetaClass::preModLoad(g_kernel_kmod_info.name);if(!handle)goto done;
     PongWifiNetStaticInit();if(OSMetaClass::postModLoad(handle)!=kIOReturnSuccess)goto done;
     pong_wifi_net_start(st.mac);log(6,"QCA6490 station ready; starting actual scan");nw_wifi_scan(nullptr,0);
    }}
   if(net) {
    // Power saving comes after the first real link on this board.
    if(aspmMode==1&&!aspmAt)aspmAt=now()+30000;
    else if(aspmMode==1&&aspmAt!=~0ull&&now()>=aspmAt){aspmAt=~0ull;enableAspm();}
    if(now()>=diagnosticsAt) {
     diagnosticsAt=now()+15000;
     IOLog("PongWifi: runtime state=%u scans=%u BSS=%u frames=%u MSI=%u receiver=%x dma-mib=%lu\n",
      st.state,nw_wifi_stats.scans,nw_wifi_stats.bss_seen,nw_wifi_stats.frames,
      __atomic_load_n(&msiArrivals,__ATOMIC_RELAXED),dbi.r(MsiStatus),(unsigned long)(ArenaBytes>>20));
     {char mhi[96];nw_wifi_mhi_state(mhi,sizeof mhi);IOLog("PongWifi: %s\n",mhi);}
     pong_wifi_net_diagnostics();
    }
   }
   waitWorker(busy?1:idleMs);
 }}
 done: stopped=1;
 pong_wifi_net_failed();
 // A mapped address does not prove a powered device. Failed GDSC/clock
 // prerequisites must not be followed by cleanup MMIO into a dead domain.
 if(hostMmioReady){if(dbi.v)dbi.w(MsiEnable,0);if(parf.v)parf.w(0x22c,0);}
 if(tlmm.v)pin(94,1u|1u<<9,0);
 log(3,"WiFi initialization stopped; normal iOS boot continues, DMA retained");thread_terminate(current_thread());thread_block(THREAD_CONTINUE_NULL);
}'''

tail_new = r'''}
extern "C" void PongWifiRandom(void *p,size_t n) {while(n){unsigned part=n>4096?4096:unsigned(n);read_random(p,part);p=static_cast<uint8_t *>(p)+part;n-=part;}}
extern "C" void pong_wifi_wake(void) {signalWorker();}
extern "C" void native_wifi_logf(int level,const char *fmt,...) {char line[256];va_list a;va_start(a,fmt);vsnprintf(line,sizeof line,fmt,a);va_end(a);log(level,line);}
// zizhan POWER-06: the shared dispatcher asks before marking every interrupt
// pending: at once after a real MSI, otherwise once per raiseMs, so an idle
// pass stops reading the device's MHI registers over PCIe.
extern "C" int pong_wifi_irq_due(uint64_t t) {
 static uint64_t last;static uint32_t seen;
 const uint32_t arrived=__atomic_load_n(&msiArrivals,__ATOMIC_RELAXED);
 if(arrived!=seen||t-last>=raiseMs){seen=arrived;last=t;return 1;}
 return 0;
}
// 802.11 power save is not requested on Thor yet: the panel never sleeps.
extern "C" int pong_wifi_ps(void) {return 0;}
// Thor does not carry the zizhan association test fixture.
extern "C" bool pong_wifi_test_reconnect(void) {return false;}
extern "C" void pong_wifi_start_optional(void) {
 pong_rpmh_init();
 // Upstream spelling: pong_wifi=1 starts the full driver. Thor selects the mode
 // with a /chosen property instead, because the boot command is at its limit:
 // thor-wifi = 1 brings the link up and stops, 2 runs the full driver.
 uint32_t mode=0;
 if(PE_parse_boot_argn("pong_wifi",&mode,sizeof mode)&&mode==1)wifiMode=2;
 else {
  auto chosen=IORegistryEntry::fromPath("/chosen",gIODTPlane);
  auto data=chosen?OSDynamicCast(OSData,chosen->getProperty("thor-wifi")):nullptr;
  uint32_t value=0;
  if(data&&data->getLength()==sizeof value)memcpy(&value,data->getBytesNoCopy(),sizeof value);
  if(chosen)chosen->release();
  wifiMode=value==1||value==2?value:0;
 }
 if(!wifiMode)return;
 static uint32_t started;if(__atomic_exchange_n(&started,1,__ATOMIC_ACQ_REL))return;
 IOLog("PongWifi: Thor mode=%u%s\n",wifiMode,wifiMode==1?" (link-only probe)":"");
 // These network classes are linked into the native kernel, not loaded as a
 // separate kext. Register their metaclasses before publishing any service.
 thread_t t=nullptr;if(kernel_thread_start(worker,nullptr,&t)==KERN_SUCCESS)thread_deallocate(t);else log(3,"WiFi worker allocation failed");
}'''

supply_block = lines(65, 178)
assert supply_block.count(parents_old) == 1
supply_block = supply_block.replace(parents_old, parents_new)

opening = lines(36, 52)
assert opening.count('constexpr size_t ArenaBytes=64*1024*1024, TableBytes=512*1024;') == 1
opening = opening.replace('constexpr size_t ArenaBytes=64*1024*1024, TableBytes=512*1024;', 'constexpr size_t TableBytes=512*1024;')
text = '\n'.join([
    header,
    opening,
    globals_new,
    lines(60, 64),
    supply_block,
    lines(179, 352),
    dma_new,
    lines(378, 396),
    isolation_new,
    lines(472, 491),
    fwget_new,
    lines(527, 554),
    worker_new,
    tail_new,
    '',
])
out.write_text(text)
print(out, len(text.splitlines()), 'lines')
