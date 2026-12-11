#include "NativeAdrenoABI.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>
#include <cstdint>
#include <initializer_list>
using IOReturn=int;
enum {kIOReturnSuccess=0,kIOReturnBadArgument=1,kIOReturnNotReady=2,kIOReturnNotFound=3,ArmSmmu4KWrite=2};
static unsigned long long native_adreno_explicit_sync_stats[3],native_adreno_host_batch_stats[5],native_adreno_coherent_skips[4];
static uint64_t tick(){return 1;}
static uint64_t (*native_adreno_vm_now_us)()=tick;
#define IOLog(...) ((void)0)
static unsigned reports;
static void reportFullscreenImport(uint64_t,uint64_t,uint64_t,size_t,unsigned,bool){++reports;}
struct NativeAdrenoCacheWork {
    uint64_t bytes=0;
    void noteMapping(uint64_t,uint64_t,unsigned){}
};
struct Memory {
    size_t n;
    bool imported_=true,explicit_sync_=false,explicit_acquire_=false;
    unsigned pub=0,acq=0;
    bool fail=false;
    size_t bytes() const {return n;}
    bool writeCombined() const {return false;}
    bool imported() const {return imported_;}
    bool explicitSync() const {return imported_ && explicit_sync_;}
    bool explicitAcquire() const {return imported_ && explicit_acquire_;}
    void useExplicitSync(bool acquire=false) {if(imported_){explicit_sync_=true;if(acquire)explicit_acquire_=true;}}

    IOReturn publishForDevice(size_t offset,size_t span,bool,bool,NativeAdrenoCacheWork *work=nullptr) {
        assert(!offset && span==n); ++pub;if(work)work->bytes+=n;return fail?91:0;
    }
    IOReturn acquireDeviceWrites(size_t offset,size_t span,NativeAdrenoCacheWork *work=nullptr) {
        assert(!offset && span==n); ++acq;if(work)work->bytes+=n;return fail?91:0;
    }
};
struct NativeAdrenoUserClient {
    struct Entry {
        uint64_t host_address,handle,iova;
        Memory memory;
        bool used=true,imported=true,mapped_state=true;
    };
    std::vector<Entry> entries;
    size_t entry_count_=0;
    bool open_=true;
    void add(uint64_t address,size_t size) {
        entries.push_back({address,entry_count_+1,address,{size}});++entry_count_;
    }
    Entry *entryAt(size_t i){return &entries.at(i);}
    IOReturn syncHostRange(const NativeAdrenoAbiSyncHostRange*);
    IOReturn syncHostBatch(const NativeAdrenoAbiSyncHostBatch*,NativeAdrenoAbiSyncHostBatchReply*);
};
IOReturn NativeAdrenoUserClient::syncHostRange(const NativeAdrenoAbiSyncHostRange *r) {
    if(!open_)return kIOReturnNotReady;
    if(!r || !r->address || !r->bytes || ((r->address|r->bytes)&4095) || r->after>2 || r->reserved ||
       r->address>UINT64_MAX-r->bytes || r->bytes>(UINT64_C(1)<<NativeAdrenoAbiMaxBoBytesShift))return kIOReturnBadArgument;
    bool matched=false,completeRange=false;uint64_t maintained=0;
    const uint64_t began=native_adreno_vm_now_us?native_adreno_vm_now_us():0;
    for(size_t i=0;i<entry_count_;++i) {
        Entry *e=entryAt(i);
        if(!e || !e->used || !e->imported || !e->mapped_state || e->host_address<r->address ||
           e->host_address-r->address>r->bytes || e->memory.bytes()>r->bytes-(e->host_address-r->address))continue;
        const IOReturn status=r->after==1?e->memory.acquireDeviceWrites(0,e->memory.bytes()):
            e->memory.publishForDevice(0,e->memory.bytes(),true,true);
        if(status)return status;
        const bool exact=e->host_address==r->address && e->memory.bytes()==r->bytes;
        // Containment covers this cache walk only. A separately imported BO
        // inside the range can be used later without the caller's wrapper.
        if(exact && r->after!=1) {
            const bool enroll=r->after==2 && !e->memory.explicitAcquire();
            e->memory.useExplicitSync(r->after==2);
            if(enroll)reportFullscreenImport(e->handle,e->host_address,e->iova,
                e->memory.bytes(),NativeAdrenoMethodSyncHostRange,exact);
        }
        if(exact)completeRange=true;
        matched=true;maintained+=e->memory.bytes();
    }
    if(!matched)return kIOReturnNotFound;
    const uint64_t now=native_adreno_vm_now_us?native_adreno_vm_now_us():0;
    native_adreno_explicit_sync_stats[0]++;native_adreno_explicit_sync_stats[1]+=maintained;
    if(now>=began)native_adreno_explicit_sync_stats[2]+=now-began;
    static unsigned reported=0;
    if(reported++<8)IOLog("[gpu host sync] pid=%d phase=%u bytes=%llu owned-imports-only\n",proc_selfpid(),r->after,(unsigned long long)r->bytes);
    // Success may replace a caller's whole-range VA maintenance. A smaller
    // import contained in the request does not prove coverage of every byte;
    // keep that caller's conservative fallback even though those live BOs
    // were maintained. No unretained host pages are ever touched here.
    return completeRange?kIOReturnSuccess:kIOReturnNotFound;
}
IOReturn NativeAdrenoUserClient::syncHostBatch(const NativeAdrenoAbiSyncHostBatch *r,NativeAdrenoAbiSyncHostBatchReply *reply) {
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
            // Only a request for this full extent opts the BO into future
            // explicit ownership. Nested imports keep their implicit walks.
            if(exact && r->after!=1) {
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
struct NativeAdrenoVm {
    struct Mapping {Memory *memory;uint64_t iova;unsigned permissions=3;bool upper=false,writeback=false;};
    std::vector<Mapping> mappings_;
    std::vector<size_t> order_;
    size_t order_count_[2]={};
    bool attached_=true,poisoned_=false,distrust_write_combined_=false;
    void map(NativeAdrenoUserClient& c){
        for(auto &e:c.entries)if(e.used && e.mapped_state){order_.push_back(mappings_.size());mappings_.push_back({&e.memory,e.iova});}
        order_count_[0]=order_.size();
    }
    size_t orderAt(unsigned,uint64_t){return 0;}
    bool coherentMapping(bool) const{return false;}
    bool importedUntouched(Memory *) const{return false;}
    bool inWindow(uint64_t,size_t,uint64_t,uint64_t){return true;}
    IOReturn fail(int v){return v;}
    IOReturn publishMapped(uint64_t,uint64_t,NativeAdrenoCacheWork *);
    IOReturn acquireImported(uint64_t,uint64_t,NativeAdrenoCacheWork *);
};
constexpr int ArmSmmu4KIoError=90;
IOReturn NativeAdrenoVm::publishMapped(uint64_t window_start,uint64_t window_bytes,NativeAdrenoCacheWork *work)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(window_bytes && window_start>UINT64_MAX-window_bytes)return kIOReturnBadArgument;
    const size_t total=order_count_[0]+order_count_[1];
    for(size_t i=window_bytes?orderAt(0,window_start):0;i<total;++i) {
        const Mapping &m=mappings_[order_[i]];
        if(window_bytes && (m.upper || m.iova>=window_start+window_bytes))break;
        if(!m.memory || !inWindow(m.iova,m.memory->bytes(),window_start,window_bytes))continue;
        if(coherentMapping(m.writeback) || importedUntouched(m.memory) || m.memory->explicitSync()) {native_adreno_coherent_skips[2]=native_adreno_coherent_skips[2]+1;continue;}
        const uint64_t prior=work?work->bytes:0;
        if(m.memory->publishForDevice(0,m.memory->bytes(),true,distrust_write_combined_,work))return fail(ArmSmmu4KIoError);
        if(work && work->bytes!=prior)work->noteMapping(prior,m.iova,m.permissions |
            (m.memory->imported()?0x100u:0u) | (m.memory->writeCombined()?0x200u:0u));
    }
    return kIOReturnSuccess;
}
IOReturn NativeAdrenoVm::acquireImported(uint64_t window_start,uint64_t window_bytes,NativeAdrenoCacheWork *work)
{
    if(!attached_ || poisoned_)return kIOReturnNotReady;
    if(window_bytes && window_start>UINT64_MAX-window_bytes)return kIOReturnBadArgument;
    const size_t total=order_count_[0]+order_count_[1];
    for(size_t i=window_bytes?orderAt(0,window_start):0;i<total;++i) {
        const Mapping &m=mappings_[order_[i]];
        if(window_bytes && (m.upper || m.iova>=window_start+window_bytes))break;
        if(!m.memory || !m.memory->imported() || !(m.permissions&ArmSmmu4KWrite) ||
            !inWindow(m.iova,m.memory->bytes(),window_start,window_bytes))continue;
        if(coherentMapping(m.writeback) || importedUntouched(m.memory) || m.memory->explicitAcquire()) {native_adreno_coherent_skips[3]=native_adreno_coherent_skips[3]+1;continue;}
        const uint64_t prior=work?work->bytes:0;
        if(m.memory->acquireDeviceWrites(0,m.memory->bytes(),work))return fail(ArmSmmu4KIoError);
        if(work && work->bytes!=prior)work->noteMapping(prior,m.iova,m.permissions |
            (m.memory->imported()?0x100u:0u) | (m.memory->writeCombined()?0x200u:0u));
    }
    return kIOReturnSuccess;
}
static constexpr uint64_t base=0x10000000,compact=18432000,padded=18841600,page=4096;
static void check(bool fixed,unsigned mode,unsigned phase,bool parent,bool exactChild) {
    NativeAdrenoUserClient c;
    if(parent)c.add(base,compact);
    const size_t child=c.entries.size();
    c.add(base+page,page);
    c.add(base+compact+0x100000,padded);
    const size_t pad=child+1;
    c.add(base+2*page,page);c.entries.back().mapped_state=false;
    const uint64_t target=exactChild?base+page:base;
    const uint64_t length=exactChild?page:compact;
    NativeAdrenoAbiSyncHostBatch r{};r.count=mode==2?8:1;r.after=phase;r.ranges[0]={target,length};
    for(unsigned j=1;j<r.count;++j)r.ranges[j]={base+0x4000000ull*j,page};
    const bool exact=parent || exactChild;
    if(mode==0) {
        NativeAdrenoAbiSyncHostRange req{target,length,phase,0};
        assert(c.syncHostRange(&req)==(exact?kIOReturnSuccess:kIOReturnNotFound));
    }else{
        NativeAdrenoAbiSyncHostBatchReply out{};
        assert(!c.syncHostBatch(&r,&out) && out.covered==(exact?1u:0u));
        assert(out.bytes==((parent && !exactChild)?compact:0)+page);
    }
    const bool childEnrolled=phase!=1 && (exactChild || !fixed);
    const auto &sm=c.entries[child].memory;
    assert(sm.pub==(phase!=1) && sm.acq==(phase==1));
    assert(sm.explicitSync()==childEnrolled);
    assert(sm.explicitAcquire()==(childEnrolled && phase==2));
    assert(!c.entries[pad].memory.explicitSync() && !c.entries[pad].memory.explicitAcquire());
    if(parent && !exactChild) {
        assert(c.entries[0].memory.explicitSync()==(phase!=1));
        assert(c.entries[0].memory.explicitAcquire()==(phase==2));
    }
    // A later normal submission/fence: production VM methods, no command-wrapper ownership call.
    NativeAdrenoVm vm;vm.map(c);
    assert(!vm.publishMapped(0,0,nullptr) && !vm.acquireImported(0,0,nullptr));
    assert(sm.pub==unsigned(phase!=1)+!childEnrolled);
    assert(sm.acq==unsigned(phase==1)+!(childEnrolled && phase==2));
    assert(c.entries[pad].memory.pub==1 && c.entries[pad].memory.acq==1);
}
static void batchOverlap(bool fixed) {
    NativeAdrenoUserClient c;c.add(base,compact);c.add(base+page,page);c.add(base+2*page,page);
    NativeAdrenoAbiSyncHostBatch r{};r.after=2;r.count=4;
    r.ranges[0]={base+page,page};r.ranges[1]={base,compact};r.ranges[2]={base+page,page};r.ranges[3]={base,compact+page};
    NativeAdrenoAbiSyncHostBatchReply out{};
    assert(!c.syncHostBatch(&r,&out) && out.covered==7 && out.bytes==compact+2*page);
    for(auto &e:c.entries)assert(e.memory.pub==1);
    assert(c.entries[0].memory.explicitAcquire() && c.entries[1].memory.explicitAcquire());
    assert(c.entries[2].memory.explicitAcquire()==!fixed);
}
static void refused() {
    NativeAdrenoUserClient c;c.add(base,page);c.entries[0].memory.fail=true;
    NativeAdrenoAbiSyncHostRange one{base,page,2,0};
    assert(c.syncHostRange(&one)==91 && !c.entries[0].memory.explicitSync());
    NativeAdrenoAbiSyncHostBatch b{};b.count=1;b.after=2;b.ranges[0]={base,page};
    NativeAdrenoAbiSyncHostBatchReply out{77,66,55};
    assert(c.syncHostBatch(&b,&out)==91 && out.covered==77 && !c.entries[0].memory.explicitAcquire());
    b.ranges[0].bytes=1;assert(c.syncHostBatch(&b,&out)==kIOReturnBadArgument);
    c.open_=false;assert(c.syncHostRange(&one)==kIOReturnNotReady);
}
int main(int argc,char **argv) {
    assert(argc==2);bool fixed=strcmp(argv[1],"candidate")==0;
    for(unsigned mode=0;mode<3;++mode)for(unsigned phase=0;phase<=2;++phase)
        for(bool parent:{false,true})for(bool child:{false,true})check(fixed,mode,phase,parent,child);
    batchOverlap(fixed);refused();
    printf("%s PASS 36 phase/range/VM cases + overlapping masks and errors. Nested BO after larger phase2: future implicit publish/acquire %s. Full compact exact enrollment and padded fallback preserved.\n", argv[1],fixed?"executed":"skipped");
}
