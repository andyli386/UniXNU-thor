from pathlib import Path
import subprocess
p=Path(__file__).resolve().parent
s=(p/'NativeAdrenoPublish.cpp').read_text()
unit=s[s.index('struct BoMapPhases {'):s.index('// A detached system descriptor')]
code=r'''
#include <cstdint>
#include <string>
#include <cstring>
#include <vector>
#include <mutex>
#include <thread>
#include <atomic>
#include <cstdio>
#include <cstdarg>
#include <cassert>
using IOReturn=unsigned;
enum { NativeAdrenoMethodBoAlloc, NativeAdrenoMethodBoImport, NativeAdrenoMethodBoMap, NativeAdrenoMethodBoFree };
static bool gBoTiming=true;
static volatile uint64_t native_adreno_vm_phase_us[2][8]={};
static std::mutex gate,logsLock;
static thread_local bool held=false;
static bool slow=false;
static std::atomic<uint64_t> tick;
static std::vector<std::string> logs;
static uint64_t now(void*) {return tick.fetch_add(1);}
static struct {std::mutex *lock;struct {uint64_t(*now_us)(void*);void*cookie;}clock;} g={&gate,{now,nullptr}};
static void IOLockLock(std::mutex*p){assert(!held);p->lock();held=true;}
static void IOLockUnlock(std::mutex*p){assert(held);held=false;p->unlock();}
static void IOLog(const char *fmt,...){assert(!held);char str[512];va_list args;va_start(args,fmt);auto n=vsnprintf(str,sizeof str,fmt,args);va_end(args);assert(n>0&&n<int(sizeof str));std::lock_guard<std::mutex> lock(logsLock);logs.emplace_back(str);}
static int proc_selfpid(){return 41;}
static void proc_selfname(char*s,size_t n){snprintf(s,n,"backboardd");}
struct M{unsigned long bytes(){return 0;}size_t spanCount(){return 0;}};
struct NativeAdrenoUserClient{M*memoryOf(uint64_t){return nullptr;}};
'''+unit+r'''
constexpr uint64_t extent=UINT64_C(64)<<20;
void add(uint64_t bytes,uint64_t us){assert(held);auto& r=native_adreno_vm_phase_us[0];r[0]++;r[7]+=bytes;r[3]+=us;r[2]+=us+1;r[5]+=us+2;}
int main(){
 IOLockLock(&gate);
 for(unsigned kind=0;kind<8;kind++){
  auto before=BoMapPhases::read();
  if(kind==0){add(extent,10);assert(before.finish(0,extent));assert(before.tables==10&&before.handoff==11&&before.preflight==12);}
  if(kind==1){native_adreno_vm_phase_us[0][5]++;assert(!before.finish(4,extent));}
  if(kind==2){assert(!before.finish(0,extent));}
  if(kind==3){add(extent,9);add(extent,10);assert(!before.finish(0,extent));}
  if(kind==4){add(extent/2,9);assert(!before.finish(0,extent));}
  if(kind==5){add(extent,9);native_adreno_vm_phase_us[0][3]=0;assert(!before.finish(0,extent));}
  if(kind==6){add(extent,9);assert(!before.finish(4,extent));}
  if(kind==7){add(extent,0);assert(before.finish(0,extent));assert(before.tables==0);}
 }
 IOLockUnlock(&gate);
 {
  BoTiming b(NativeAdrenoMethodBoAlloc);b.bytes=extent;b.report(0);
  assert(logs.size()==1&&logs.back().find("phase")==std::string::npos);
 }
 {
  BoTiming b(NativeAdrenoMethodBoMap);b.largeMap=true;b.report(1);
  assert(logs.back().find("status=0x1 map_phase_valid=0\n")!=std::string::npos);
  assert(logs.back().find("tables_us=")==std::string::npos);
 }
 {
  BoTiming b(NativeAdrenoMethodBoMap);b.bytes=4096;b.report(0);
  assert(logs.back().find("phase")==std::string::npos);
 }
 const auto beforeConcurrent=logs.size();
 std::vector<std::thread> workers;
 for(unsigned k=0;k<16;k++)workers.emplace_back([k]{
  for(unsigned i=0;i<32;i++){
   BoTiming b(NativeAdrenoMethodBoMap);b.bytes=extent;b.largeMap=true;
   b.lock();b.mapPhases=BoMapPhases::read();const unsigned t=k*32+i+1;add(extent,t);
   b.mapPhaseValid=b.mapPhases.finish(0,extent);b.unlock();
   assert(b.mapPhaseValid&&b.mapPhases.tables==t&&b.mapPhases.handoff==t+1&&b.mapPhases.preflight==t+2);
   tick.fetch_add(5000);b.report(0);
  }
 });
 for(auto& w:workers)w.join();
 assert(logs.size()==beforeConcurrent+12);
 for(auto i=beforeConcurrent;i<logs.size();i++){
  unsigned long long t=0,h=0,pre=0;const auto& line=logs[i];const char *suffix=strstr(line.c_str(),"map_phase_valid=1");
  assert(suffix && sscanf(suffix,"map_phase_valid=1 tables_us=%llu handoff_us=%llu preflight_us=%llu",&t,&h,&pre)==3 && t+1==h && h+1==pre);
 }
 gBoTiming=false;BoTiming off(NativeAdrenoMethodBoMap);assert(!off.operation);
 const auto n=logs.size();off.report(1);assert(logs.size()==n);
 puts("PASS exact source: failed/partial map, 0/1/multiple maps, extent mismatch, reset, zero duration, previous surrounding maps, small map, logging off, concurrent attribution and existing log quotas");
}
'''
assert 'timing.largeMap=method==NativeAdrenoMethodBoMap && timing.bytes>=32u*1024u*1024u' in s
start=s.index('timing.largeMap=');end=s.index('timing.report(status)',start)
part=s[start:end]
assert s.rfind('timing.lock();',0,start)>s.rfind('timing.unlock();',0,start)
assert part.index('BoMapPhases::read()')<part.index('core_->dispatch(')<part.index('.mapPhases.finish(')<part.index('timing.unlock()')
assert part.count('timing.unlock()')==1 and 'IOLog' not in part
(p/'test.cpp').write_text(code)
subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-O2','-fsanitize=address,undefined',str(p/'test.cpp'),'-o',str(p/'test')],check=True)
subprocess.run([str(p/'test')],check=True)
