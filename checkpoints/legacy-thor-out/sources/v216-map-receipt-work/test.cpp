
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
struct BoMapPhases {
    uint64_t count, bytes, tables, handoff, preflight;

    static BoMapPhases read()
    {
        const volatile uint64_t *row=native_adreno_vm_phase_us[0];
        return {row[0],row[7],row[3],row[2],row[5]};
    }
    bool finish(IOReturn status,uint64_t expectedBytes)
    {
        const BoMapPhases end=read();
        if(status || end.count<=count || end.count-count!=1 ||
           end.bytes<bytes || end.bytes-bytes!=expectedBytes ||
           end.tables<tables || end.handoff<handoff || end.preflight<preflight)return false;
        tables=end.tables-tables;
        handoff=end.handoff-handoff;
        preflight=end.preflight-preflight;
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
    BoMapPhases mapPhases{};
    bool largeMap=false, mapPhaseValid=false;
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
            if(mapPhaseValid) {
                snprintf(phaseText,sizeof phaseText," map_phase_valid=1 tables_us=%llu handoff_us=%llu preflight_us=%llu",
                    (unsigned long long)mapPhases.tables,(unsigned long long)mapPhases.handoff,
                    (unsigned long long)mapPhases.preflight);
                suffix=phaseText;
            } else suffix=" map_phase_valid=0";
        }
        IOLog("PONG GPU MEM: %s %s pid=%d bytes=%llu spans=%zu elapsed_us=%llu lock_wait_us=%llu lock_hold_us=%llu prep_us=%llu status=0x%x%s\n",
            operation,caller,proc_selfpid(),(unsigned long long)bytes,spans,
            (unsigned long long)elapsed,(unsigned long long)waited,
            (unsigned long long)held,(unsigned long long)prep,
            static_cast<unsigned>(status),suffix);
        if(!strcmp(operation,"free"))
            IOLog("PONG GPU MEM FREE DETAIL: pid=%d bytes=%llu drain_us=%llu passes=%u unwire_us=%llu unmapped_system=%u deferred=%u bofree_v177_rechecks=%u\n",
                proc_selfpid(),(unsigned long long)bytes,(unsigned long long)drain,drain_passes,
                (unsigned long long)unwire,unmapped_system?1u:0u,deferred_unwire?1u:0u,drain_wake_rechecks);
    }
};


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
