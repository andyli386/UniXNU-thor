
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
struct BoVmPhases {
    enum Operation { Map, Unmap };
    uint64_t count, bytes, tables, handoff, lastPhase, total;

    static BoVmPhases read(Operation operation)
    {
        const volatile uint64_t *row=native_adreno_vm_phase_us[operation];
        const uint64_t tables=row[3],handoff=row[2],lastPhase=row[5];
        const uint64_t total=operation==Unmap?row[1]+handoff+tables+row[4]+lastPhase:0;
        return {row[0],row[7],tables,handoff,lastPhase,total};
    }
    bool finish(Operation operation,IOReturn status,uint64_t expectedBytes)
    {
        const BoVmPhases end=read(operation);
        if(status || end.count<=count || end.count-count!=1 ||
           end.bytes<bytes || end.bytes-bytes!=expectedBytes ||
           end.tables<tables || end.handoff<handoff || end.lastPhase<lastPhase || end.total<total)return false;
        tables=end.tables-tables;
        handoff=end.handoff-handoff;
        lastPhase=end.lastPhase-lastPhase;
        total=end.total-total;
        return true;
    }
};

/* memlog also enables bounded diagnostics for the native memory selectors.
 * Take elapsed and lock timestamps on the GPU clock, and emit after unlock. */
struct BoTiming {
    struct Receipts { unsigned initial, slow; };
    const char *operation=nullptr;
    Receipts *receipts=nullptr;
    uint64_t start=0, acquired=0, held=0, waited=0, prep=0, bytes=0;
    uint64_t drain=0, unwire=0;
    unsigned drain_passes=0, drain_wake_rechecks=0;
    BoVmPhases phases{};
    bool largeMap=false,largeFree=false,phaseValid=false;
    bool unmapped_system=false,deferred_unwire=false;
    size_t spans=0;

    explicit BoTiming(uint32_t method)
    {
        static Receipts counts[4];
        if(!gBoTiming)return;
        unsigned index;
        switch(method) {
        case NativeAdrenoMethodBoAlloc: operation="alloc";index=0;break;
        case NativeAdrenoMethodBoImport:operation="import";index=1;break;
        case NativeAdrenoMethodBoMap:   operation="map";index=2;break;
        case NativeAdrenoMethodBoFree:  operation="free";index=3;break;
        default:return;
        }
        receipts=&counts[index];
        start=now();
    }
    static uint64_t now() {return g.clock.now_us(g.clock.cookie);}
    void lock()
    {
        const uint64_t began=operation?now():0;
        IOLockLock(g.lock);
        if(operation) {acquired=now();waited+=acquired-began;}
    }
    void unlock()
    {
        if(operation)held+=now()-acquired;
        IOLockUnlock(g.lock);
    }
    void extent(NativeAdrenoUserClient *client,const void *handle)
    {
        if(!operation)return;
        uint64_t key=0;
        memcpy(&key,handle,sizeof key);
        if(auto *memory=client->memoryOf(key)) {
            bytes=memory->bytes();
            spans=memory->spanCount();
        }
    }
    static bool take(unsigned &count,unsigned limit)
    {
        unsigned used=__atomic_load_n(&count,__ATOMIC_RELAXED);
        while(used<limit) {
            if(__atomic_compare_exchange_n(&count,&used,used+1,true,
                __ATOMIC_RELAXED,__ATOMIC_RELAXED))return true;
        }
        return false;
    }
    void report(IOReturn status) const
    {
        if(!operation)return;
        const uint64_t elapsed=now()-start;
        if(!take(receipts->initial,2) &&
           (!(status || elapsed>=4000) || !take(receipts->slow,12)))return;
        char caller[20]={};
        proc_selfname(caller,sizeof caller);
        char phaseText[128];
        const char *suffix="";
        if(largeMap) {
            if(phaseValid) {
                snprintf(phaseText,sizeof phaseText," map_phase_valid=1 tables_us=%llu handoff_us=%llu preflight_us=%llu",
                    (unsigned long long)phases.tables,(unsigned long long)phases.handoff,
                    (unsigned long long)phases.lastPhase);
                suffix=phaseText;
            } else suffix=" map_phase_valid=0";
        }
        IOLog("PONG GPU MEM: %s %s pid=%d bytes=%llu spans=%zu elapsed_us=%llu lock_wait_us=%llu lock_hold_us=%llu prep_us=%llu status=0x%x%s\n",
            operation,caller,proc_selfpid(),(unsigned long long)bytes,spans,
            (unsigned long long)elapsed,(unsigned long long)waited,
            (unsigned long long)held,(unsigned long long)prep,
            static_cast<unsigned>(status),suffix);
        if(!strcmp(operation,"free")) {
            suffix="";
            if(largeFree) {
                if(phaseValid) {
                    snprintf(phaseText,sizeof phaseText," vm_us=%llu acquire_us=%llu tables_us=%llu retire_us=%llu",
                        (unsigned long long)phases.total,(unsigned long long)phases.handoff,
                        (unsigned long long)phases.tables,(unsigned long long)phases.lastPhase);
                    suffix=phaseText;
                } else suffix=" vm_unmap_unavailable=1";
            }
            IOLog("PONG GPU MEM FREE DETAIL: pid=%d bytes=%llu drain_us=%llu passes=%u unwire_us=%llu unmapped_system=%u deferred=%u bofree_v177_rechecks=%u%s\n",
                proc_selfpid(),(unsigned long long)bytes,(unsigned long long)drain,drain_passes,
                (unsigned long long)unwire,unmapped_system?1u:0u,deferred_unwire?1u:0u,drain_wake_rechecks,suffix);
        }
    }
};


constexpr uint64_t extent=UINT64_C(64)<<20;
void add(uint64_t bytes,uint64_t us){assert(held);auto& r=native_adreno_vm_phase_us[0];r[0]++;r[7]+=bytes;r[3]+=us;r[2]+=us+1;r[5]+=us+2;}
int main(){
 IOLockLock(&gate);
 for(unsigned kind=0;kind<8;kind++){
  auto before=BoVmPhases::read(BoVmPhases::Map);
  if(kind==0){add(extent,10);assert(before.finish(BoVmPhases::Map,0,extent));assert(before.tables==10&&before.handoff==11&&before.lastPhase==12);}
  if(kind==1){native_adreno_vm_phase_us[0][5]++;assert(!before.finish(BoVmPhases::Map,4,extent));}
  if(kind==2){assert(!before.finish(BoVmPhases::Map,0,extent));}
  if(kind==3){add(extent,9);add(extent,10);assert(!before.finish(BoVmPhases::Map,0,extent));}
  if(kind==4){add(extent/2,9);assert(!before.finish(BoVmPhases::Map,0,extent));}
  if(kind==5){add(extent,9);native_adreno_vm_phase_us[0][3]=0;assert(!before.finish(BoVmPhases::Map,0,extent));}
  if(kind==6){add(extent,9);assert(!before.finish(BoVmPhases::Map,4,extent));}
  if(kind==7){add(extent,0);assert(before.finish(BoVmPhases::Map,0,extent));assert(before.tables==0);}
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
   b.lock();b.phases=BoVmPhases::read(BoVmPhases::Map);const unsigned t=k*32+i+1;add(extent,t);
   b.phaseValid=b.phases.finish(BoVmPhases::Map,0,extent);b.unlock();
   assert(b.phaseValid&&b.phases.tables==t&&b.phases.handoff==t+1&&b.phases.lastPhase==t+2);
   tick.fetch_add(5000);b.report(0);
  }
 });
 for(auto& w:workers)w.join();
 assert(logs.size()==beforeConcurrent+12);
 for(auto i=beforeConcurrent;i<logs.size();i++){
  unsigned long long t=0,h=0,pre=0;const auto& line=logs[i];const char *suffix=strstr(line.c_str(),"map_phase_valid=1");
  assert(suffix && sscanf(suffix,"map_phase_valid=1 tables_us=%llu handoff_us=%llu preflight_us=%llu",&t,&h,&pre)==3 && t+1==h && h+1==pre);
 }

 {
  BoTiming first(NativeAdrenoMethodBoFree);first.largeFree=true;first.report(7);
  assert(logs.back().find("vm_unmap_unavailable=1")!=std::string::npos);
  assert(logs.back().find("tables_us=")==std::string::npos);
  BoTiming small(NativeAdrenoMethodBoFree);small.report(0);
  assert(logs.back().find("vm_")==std::string::npos);
  IOLockLock(&gate);
  auto& r=native_adreno_vm_phase_us[1];
  auto update=[&](unsigned count,uint64_t amount,uint64_t x) {
    r[0]+=count;r[7]+=amount;r[1]+=x;r[2]+=2*x;r[3]+=3*x;r[4]+=4*x;r[5]+=5*x;
  };
  for(unsigned k=0;k<8;k++) {
   auto f=BoVmPhases::read(BoVmPhases::Unmap);
   if(k==0){add(extent,1234);assert(!f.finish(BoVmPhases::Unmap,0,extent));}
   if(k==1){update(2,extent,1);assert(!f.finish(BoVmPhases::Unmap,0,extent));}
   if(k==2){update(1,extent-4096,2);assert(!f.finish(BoVmPhases::Unmap,0,extent));}
   if(k==3){update(1,extent,3);assert(!f.finish(BoVmPhases::Unmap,7,extent));}
   if(k==4){update(1,extent,0);assert(f.finish(BoVmPhases::Unmap,0,extent));assert(f.total==0);}
   if(k==5){update(1,extent,4);r[3]=0;assert(!f.finish(BoVmPhases::Unmap,0,extent));}
   if(k==6){update(1,extent,7);assert(f.finish(BoVmPhases::Unmap,0,extent));assert(f.total==105&&f.handoff==14&&f.tables==21&&f.lastPhase==35);}
   if(k==7){update(1,extent,0);r[1]=0;assert(!f.finish(BoVmPhases::Unmap,0,extent));}
  }
  IOLockUnlock(&gate);
  const auto count=logs.size();std::vector<std::thread> frees;
  for(unsigned k=0;k<8;k++)frees.emplace_back([k,&update]{
   for(unsigned i=0;i<16;i++){
    unsigned x=k*16+i+1;
    BoTiming f(NativeAdrenoMethodBoFree);f.bytes=extent;f.largeFree=true;
    f.lock();f.phases=BoVmPhases::read(BoVmPhases::Unmap);update(1,extent,x);
    f.phaseValid=f.phases.finish(BoVmPhases::Unmap,0,extent);f.unlock();
    assert(f.phaseValid&&f.phases.total==15*x&&f.phases.handoff==2*x&&f.phases.tables==3*x&&f.phases.lastPhase==5*x);
    tick.fetch_add(5000);f.report(0);
   }
  });
  for(auto& t:frees)t.join();
  assert(logs.size()==count+24);
  unsigned found=0;
  for(auto i=count;i<logs.size();i++){
   const char* detail=strstr(logs[i].c_str()," vm_us=");if(!detail)continue;
   unsigned long long vm=0,a=0,t=0,r=0;
   assert(sscanf(detail," vm_us=%llu acquire_us=%llu tables_us=%llu retire_us=%llu",&vm,&a,&t,&r)==4);
   assert(vm==5*t&&3*r==vm&&15*a==2*vm);found++;
  }
  assert(found==12);
 }
 gBoTiming=false;BoTiming off(NativeAdrenoMethodBoMap);assert(!off.operation);
 const auto n=logs.size();off.report(1);assert(logs.size()==n);
 puts("PASS exact source: failed/partial map, 0/1/multiple maps, extent mismatch, reset, zero duration, previous surrounding maps, small map/free, logging off, concurrent map/free attribution, distinct rows, unchanged pair-of-log quotas, VM total, cache acquire, SMMU tables, retire");
}
