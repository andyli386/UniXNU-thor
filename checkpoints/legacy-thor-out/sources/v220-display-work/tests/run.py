from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent.parent
for mode in ['test','bench','address']:
 s='''
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <random>
#include <numeric>
using IOReturn=int;using vm_offset_t=uintptr_t;using ppnum_t=uint64_t;
constexpr int kIOReturnSuccess=0,kIOReturnUnsupported=-1;
enum NativeAdrenoCacheOperation {NativeAdrenoClean,NativeAdrenoCleanInvalidate,NativeAdrenoInvalidate};
struct NativeAdrenoPhysicalSpan {uint64_t offset,physical,bytes;uintptr_t aperture;};
volatile uint64_t testCTR=4ul<<16;
uint64_t skipPage=0,failPage=0;
bool pmap_valid_page(ppnum_t page){return page!=skipPage;}
uintptr_t phystokv(uint64_t p){return (p>>12)==failPage?0:p+0x10000000;}
'''
 if mode=='test':
  s+='''
bool varyCTR=false;unsigned ctrReads=0;uint64_t readCTR(){if(!varyCTR)return testCTR;return uint64_t(4+(ctrReads++%2))<<16;}
using Ev=std::pair<int,uintptr_t>;std::vector<Ev> events;unsigned pinned=0;
void record(int kind,uintptr_t addr){assert(pinned);events.emplace_back(kind,addr);}
void disable_preemption(){assert(!pinned);++pinned;record(3,0);}
void enable_preemption(){assert(pinned==1);record(4,0);--pinned;}
'''
 else:
  s+='void disable_preemption(){asm volatile("":::"memory");} void enable_preemption(){asm volatile("":::"memory");}\n'
 for side in ['base','candidate']:
  src=(p/side/'submit/NativeAdrenoCpu.cpp').read_text()
  hot=src[src.index('template <NativeAdrenoCacheOperation Operation>'):src.index('static IOReturn maintainOwnedPages')]
  physical=src[src.index('static constexpr size_t kPhysicalPageBytes'):src.index('namespace {\nstruct ParallelCacheWork')]
  physical=physical.replace('__asm__ volatile("mrs %0, ctr_el0":"=r"(ctr))','ctr=testCTR').replace('static IOReturn maintainPhysicalRange','__attribute__((noinline)) IOReturn maintainPhysicalRange')
  if mode=='test':
   physical=physical.replace('ctr=testCTR','ctr=readCTR()')
   for name,op in [('cvac',0),('civac',1),('ivac',2)]:
    hot=hot.replace('__asm__ volatile("dc '+name+', %0" :: "r"(address) : "memory")',f'record({op},address)')
   physical=physical.replace('__asm__ volatile("dsb sy":::"memory")','record(5,0)')
  if mode=='address':
   for op in ['cvac','civac','ivac']:hot=hot.replace('dc '+op+', %0','// %0')
  s+='namespace '+side+' {\n'+hot+physical+'\n}\n'
 s+=(p/'tests'/(('bench' if mode=='address' else mode)+'-main.cpp')).read_text()
 f=p/'tests'/(mode+'.cpp');f.write_text(s);dst=p/'build'/mode
 subprocess.run(['clang++','-arch','arm64','-std=c++17','-Os',str(f),'-o',str(dst)],check=True)
 print(mode,flush=True);subprocess.run([str(dst)],check=True)
