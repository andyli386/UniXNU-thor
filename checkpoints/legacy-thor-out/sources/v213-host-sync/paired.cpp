#include <cassert>
#include <cstdint>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <vector>
#include <algorithm>
#include <chrono>
#include <ctime>
#include <random>
#include <utility>
using std::size_t;
using IOReturn=int;
enum {kIOReturnNotReady=1,kIOReturnBadArgument=2,kIOReturnSuccess=0,NativeAdrenoAbiMaxBoBytesShift=30,NativeAdrenoMethodSyncHostBatch=21};
struct Range {uint64_t address,bytes;};
struct NativeAdrenoAbiSyncHostBatch {unsigned count,after;Range ranges[64];};
struct NativeAdrenoAbiSyncHostBatchReply {uint64_t covered,bytes,elapsed_us;};
static uint64_t (*native_adreno_vm_now_us)()=nullptr;
static uint64_t native_adreno_explicit_sync_stats[3],native_adreno_host_batch_stats[5];
static bool record=false;static int fail=-1;static std::vector<uint64_t> events;
static void reportFullscreenImport(uint64_t h,uint64_t,uint64_t,size_t,unsigned,bool exact) {
    if(record)events.push_back((h<<6)|16|(exact?1:0));
}
struct Memory {
    uint32_t slot=0;uint64_t length=0;bool explicit_=false;
    size_t bytes() const {return length;}
    int op(int mode){if(record)events.push_back((uint64_t(slot)<<6)|mode);return int(slot)==fail?17:0;}
    int acquireDeviceWrites(size_t,size_t){return op(1);}
    int publishForDevice(size_t,size_t,bool a,bool b){assert(a&&b);return op(2);}
    bool explicitAcquire(){return explicit_;}
    void useExplicitSync(bool b){explicit_=b;if(record)events.push_back((uint64_t(slot)<<6)|8|b);}
};
struct Entry {Memory memory;bool used=false,imported=false,mapped_state=false;uint64_t host_address=0,handle=0,iova=0;char padding[320]{};};
struct Client {
    static constexpr size_t max=16384;
    bool open_=true;size_t entry_count_;uint64_t imported_slots_[max/64]{};
    std::vector<Entry> slots;
    Client(size_t count):entry_count_(count),slots(count){}
    Entry *entryAt(size_t i){return i<entry_count_?&slots[i]:nullptr;}
    void set(size_t i,uint64_t addr,uint64_t bytes,bool imported,bool mapped){
        Entry& e=slots[i];e.memory.slot=i;e.used=true;e.imported=imported;e.mapped_state=mapped;
        e.memory.length=bytes;e.handle=i+1;e.iova=0xb000;e.host_address=addr;
        if(imported)imported_slots_[i/64]|=UINT64_C(1)<<(i%64);
        else imported_slots_[i/64]&=~(UINT64_C(1)<<(i%64));
    }
    IOReturn baseline(const NativeAdrenoAbiSyncHostBatch*,NativeAdrenoAbiSyncHostBatchReply*);
    IOReturn candidate(const NativeAdrenoAbiSyncHostBatch*,NativeAdrenoAbiSyncHostBatchReply*);
};
IOReturn Client::baseline(const NativeAdrenoAbiSyncHostBatch *r,NativeAdrenoAbiSyncHostBatchReply *reply) {
    if(!open_)return kIOReturnNotReady;
    if(!r || !reply || !r->count || r->count>64 || r->after>2)return kIOReturnBadArgument;
    for(unsigned j=0;j<r->count;++j) {
        const auto &range=r->ranges[j];
        if(!range.address || !range.bytes || ((range.address|range.bytes)&4095) ||
           range.address>UINT64_MAX-range.bytes || range.bytes>(UINT64_C(1)<<NativeAdrenoAbiMaxBoBytesShift))return kIOReturnBadArgument;
    }
    NativeAdrenoAbiSyncHostBatchReply result{};uint64_t entries=0;
    const uint64_t began=native_adreno_vm_now_us?native_adreno_vm_now_us():0;
    // All entries/ranges remain pinned by the same connection and gate.
    // An entry covered by overlapping ranges is maintained once per phase,
    // with the same physical-cache operation as method19. No phase carries
    // a "clean" decision into another command or a new producer write.
    for(size_t i=0;i<entry_count_;++i) {
        Entry *e=entryAt(i);
        if(!e || !e->used || !e->imported || !e->mapped_state)continue;
        bool matched=false;uint64_t exact=0;
        for(unsigned j=0;j<r->count;++j) {
            const auto &range=r->ranges[j];
            if(e->host_address<range.address || e->host_address-range.address>range.bytes ||
               e->memory.bytes()>range.bytes-(e->host_address-range.address))continue;
            matched=true;
            if(e->host_address==range.address && e->memory.bytes()==range.bytes)exact|=UINT64_C(1)<<j;
        }
        if(!matched)continue;
        const IOReturn status=r->after==1?e->memory.acquireDeviceWrites(0,e->memory.bytes()):
            e->memory.publishForDevice(0,e->memory.bytes(),true,true);
        if(status)return status;
        if(r->after!=1) {
            const bool enroll=r->after==2 && !e->memory.explicitAcquire();
            e->memory.useExplicitSync(r->after==2);
            if(enroll)reportFullscreenImport(e->handle,e->host_address,e->iova,
                e->memory.bytes(),NativeAdrenoMethodSyncHostBatch,exact!=0);
        }
        result.covered|=exact;result.bytes+=e->memory.bytes();++entries;
    }
    const uint64_t now=native_adreno_vm_now_us?native_adreno_vm_now_us():0;
    if(now>=began)result.elapsed_us=now-began;
    native_adreno_explicit_sync_stats[0]++;native_adreno_explicit_sync_stats[1]+=result.bytes;
    native_adreno_explicit_sync_stats[2]+=result.elapsed_us;
    native_adreno_host_batch_stats[0]++;native_adreno_host_batch_stats[1]+=r->count;
    native_adreno_host_batch_stats[2]+=entries;native_adreno_host_batch_stats[3]+=result.elapsed_us;
    native_adreno_host_batch_stats[4]+=entry_count_;
    *reply=result;return kIOReturnSuccess;
}
IOReturn Client::candidate(const NativeAdrenoAbiSyncHostBatch *r,NativeAdrenoAbiSyncHostBatchReply *reply) {
    if(!open_)return kIOReturnNotReady;
    if(!r || !reply || !r->count || r->count>64 || r->after>2)return kIOReturnBadArgument;
    bool disjoint=r->count>=8;
    uint64_t previousEnd=0;
    for(unsigned j=0;j<r->count;++j) {
        const auto &range=r->ranges[j];
        if(!range.address || !range.bytes || ((range.address|range.bytes)&4095) ||
           range.address>UINT64_MAX-range.bytes || range.bytes>(UINT64_C(1)<<NativeAdrenoAbiMaxBoBytesShift))return kIOReturnBadArgument;
        if(range.address<previousEnd)disjoint=false;
        previousEnd=range.address+range.bytes;
    }
    NativeAdrenoAbiSyncHostBatchReply result{};uint64_t entries=0;
    const uint64_t began=native_adreno_vm_now_us?native_adreno_vm_now_us():0;
    // All entries/ranges remain pinned by the same connection and gate.
    // An entry covered by overlapping ranges is maintained once per phase,
    // with the same physical-cache operation as method19. No phase carries
    // a "clean" decision into another command or a new producer write.
    // Select the lookup once per batch to keep other ABI callers on the original scan.
    const auto maintain=[&](const auto &findRange) -> IOReturn {
        for(size_t i=0;i<entry_count_;++i) {
            Entry *e=entryAt(i);
            if(!e || !e->used || !e->imported || !e->mapped_state)continue;
            uint64_t exact=0;
            if(!findRange(e,exact))continue;
            const IOReturn status=r->after==1?e->memory.acquireDeviceWrites(0,e->memory.bytes()):
                e->memory.publishForDevice(0,e->memory.bytes(),true,true);
            if(status)return status;
            if(r->after!=1) {
                const bool enroll=r->after==2 && !e->memory.explicitAcquire();
                e->memory.useExplicitSync(r->after==2);
                if(enroll)reportFullscreenImport(e->handle,e->host_address,e->iova,
                    e->memory.bytes(),NativeAdrenoMethodSyncHostBatch,exact!=0);
            }
            result.covered|=exact;result.bytes+=e->memory.bytes();++entries;
        }
        return kIOReturnSuccess;
    };
    IOReturn status;
    if(disjoint) {
        status=maintain([&](const Entry *e,uint64_t &exact) {
            // The last base at or below the import is its only possible containing range.
            if(e->host_address<r->ranges[0].address || e->host_address>previousEnd)return false;
            unsigned lo=0,hi=r->count;
            while(lo+1<hi) {
                const unsigned mid=lo+(hi-lo)/2;
                if(r->ranges[mid].address<=e->host_address)lo=mid;
                else hi=mid;
            }
            const auto &range=r->ranges[lo];
            const uint64_t offset=e->host_address-range.address;
            if(offset>range.bytes || e->memory.bytes()>range.bytes-offset)return false;
            if(!offset && e->memory.bytes()==range.bytes)exact=UINT64_C(1)<<lo;
            return true;
        });
    } else {
        status=maintain([&](const Entry *e,uint64_t &exact) {
            bool matched=false;
            for(unsigned j=0;j<r->count;++j) {
                const auto &range=r->ranges[j];
                if(e->host_address<range.address || e->host_address-range.address>range.bytes ||
                   e->memory.bytes()>range.bytes-(e->host_address-range.address))continue;
                matched=true;
                if(e->host_address==range.address && e->memory.bytes()==range.bytes)exact|=UINT64_C(1)<<j;
            }
            return matched;
        });
    }
    if(status)return status;
    const uint64_t now=native_adreno_vm_now_us?native_adreno_vm_now_us():0;
    if(now>=began)result.elapsed_us=now-began;
    native_adreno_explicit_sync_stats[0]++;native_adreno_explicit_sync_stats[1]+=result.bytes;
    native_adreno_explicit_sync_stats[2]+=result.elapsed_us;
    native_adreno_host_batch_stats[0]++;native_adreno_host_batch_stats[1]+=r->count;
    native_adreno_host_batch_stats[2]+=entries;native_adreno_host_batch_stats[3]+=result.elapsed_us;
    native_adreno_host_batch_stats[4]+=entry_count_;
    *reply=result;return kIOReturnSuccess;
}
static size_t cases=0;
static void same(Client& client,NativeAdrenoAbiSyncHostBatch *request){
    Client saved=client;record=true;events.clear();
    NativeAdrenoAbiSyncHostBatchReply a{73,29,3},b=a;
    int sa=client.baseline(request,&a);auto ea=events;
    auto old=std::move(client);client=std::move(saved);events.clear();
    int sb=client.candidate(request,&b);
    assert(sa==sb && a.covered==b.covered && a.bytes==b.bytes && a.elapsed_us==b.elapsed_us && ea==events);
    for(size_t i=0;i<client.entry_count_;++i)assert(client.slots[i].memory.explicit_==old.slots[i].memory.explicit_);
    ++cases;record=false;
}
static void test(){
    Client c(128);NativeAdrenoAbiSyncHostBatch r{};
    for(unsigned i:{0,1,7,61,62,63,64,65,79,127})c.set(i,0x20000,4096,true,true);
    c.set(8,0x21000,4096,true,true);c.set(11,0x20000,8192,true,true);
    c.set(12,0x1f000,8192,true,true);c.set(22,0x20000,4096,false,true);
    c.set(55,0x20000,4096,true,false);c.set(90,0x20000,4096,true,true);c.slots[90].used=false;
    for(unsigned i=0;i<64;++i)r.ranges[i]={0x40000+uint64_t(i)*4096,4096};
    r.ranges[1]={0x1f000,8192};r.ranges[17]={0x20000,8192};r.ranges[62]=r.ranges[63]={0x20000,4096};r.count=64;
    for(auto m:{0,1,2}){r.after=m;for(int f:{-1,0,7,64,127}){fail=f;same(c,&r);}}
    fail=-1;NativeAdrenoAbiSyncHostBatchReply check{};
    assert(c.candidate(&r,&check)==0 && check.covered==((UINT64_C(3)<<62)|(1ull<<1)|(1ull<<17)));
    c.set(64,0x70000,8192,false,true);same(c,&r);c.set(64,0x20000,4096,true,true);same(c,&r);
    for(auto n:{0u,65u,2u}) {auto v=r;v.count=n;if(n==2)v.after=3;same(c,&v);}
    for(Range inv:std::vector<Range>{{0,4096},{1,4096},{4096,0},{4096,4097},{UINT64_MAX-4095,8192},{4096,UINT64_C(1)<<31}}){auto v=r;v.ranges[63]=inv;same(c,&v);}
    same(c,nullptr);c.open_=false;same(c,&r);c.open_=true;
    auto extreme=r;extreme.count=10;
    for(unsigned j=0;j<10;j++)extreme.ranges[j]={UINT64_MAX-4095-4096*(10ul-j),4096};
    c.set(0,0x1000,4096,true,true);c.set(1,extreme.ranges[9].address+4096,0,true,true);
    c.set(2,extreme.ranges[3].address,4096,true,true);c.set(3,UINT64_MAX-8191,UINT64_MAX,true,true);
    same(c,&extreme);std::swap(extreme.ranges[0],extreme.ranges[9]);same(c,&extreme);
    Client large(16384);large.set(16383,0x20000,4096,true,true);same(large,&r);
    std::mt19937 random(10423);for(int k=0;k<1500;++k){
        unsigned n=128u*(1+random()%4);Client x(n);
        for(unsigned i=0;i<n;++i)if(random()%3)x.set(i,(1+random()%160)*4096ull,(1+random()%5)*4096ull,random()%4!=0,random()%5!=0);
        NativeAdrenoAbiSyncHostBatch q{};q.count=1+random()%64;q.after=random()%3;
        for(unsigned j=0;j<q.count;++j)q.ranges[j]={(1+random()%160)*4096ull,(1+random()%8)*4096ull};
        if(k%3==1){std::sort(q.ranges,q.ranges+q.count,[](Range a,Range b){return a.address<b.address;});}
        if(k%3==2){for(unsigned j=0;j<q.count;j++)q.ranges[j]={(1+3*j)*4096ull,8192};}
        fail=(k%7==0?int(random()%n):-1);same(x,&q);
    }
    printf("paired differential cases=%zu; status, phase order, error prefix, reply, explicit ownership equal\n",cases);
}
static volatile uint64_t sink=0;
using Method=IOReturn(Client::*)(const NativeAdrenoAbiSyncHostBatch*,NativeAdrenoAbiSyncHostBatchReply*);
static void bench(){
    for(bool ordered:{true,false})for(auto num:{27u,128u,640u,1280u}){
        unsigned n=1280;Client c(n);
        for(unsigned i=0;i<n;i++)c.set(i,0x10000ull+8192ull*i,4096,false,true);
        NativeAdrenoAbiSyncHostBatch q{};q.count=27;q.after=1;
        for(unsigned j=0;j<num;++j){unsigned i=(j*113)%n;c.set(i,0x10000ull+8192ull*i,4096,true,true);if(j<27)q.ranges[j]={c.slots[i].host_address,4096};}
        if(ordered)std::sort(q.ranges,q.ranges+q.count,[](Range a,Range b){return a.address<b.address;});
        const Method funcs[]={&Client::baseline,&Client::candidate};
        std::vector<double> samples[2];
        for(int trial=0;trial<9;trial++)for(int x=0;x<2;x++){
          int k=(trial+x)%2;auto start=clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID);uint64_t fold=0;
          for(int t=0;t<1000;t++){NativeAdrenoAbiSyncHostBatchReply out{};auto rc=(c.*funcs[k])(&q,&out);fold+=out.bytes+out.covered+rc;}
          sink=fold;double us=double(clock_gettime_nsec_np(CLOCK_THREAD_CPUTIME_ID)-start)/1e6;
          samples[k].push_back(us);
        }
        for(auto& s:samples)std::sort(s.begin(),s.end());
        printf("ordered=%d,slots=%u,imports=%u,ranges=27,baseline_us=%.3f,candidate_us=%.3f\n",ordered,n,num,samples[0][4],samples[1][4]);
    }
}
int main(int argc,char**){if(argc==1)test();else bench();}
