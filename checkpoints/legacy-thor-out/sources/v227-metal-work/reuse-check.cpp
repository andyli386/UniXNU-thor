
#include <cassert>
#include <cstdio>
#include <cstdint>
#include <algorithm>
using IOReturn=int;
enum { kIOReturnSuccess, kIOReturnNotReady, kIOReturnBadArgument, NativeAdrenoAbiMaxBoBytesShift=30,NativeAdrenoMethodSyncHostBatch=36 };
uint64_t native_adreno_explicit_sync_stats[3],native_adreno_host_batch_stats[5];
uint64_t zero_clock(){return 0;}
uint64_t (*native_adreno_vm_now_us)()=zero_clock;
struct Range { uint64_t address,bytes; };
struct NativeAdrenoAbiSyncHostBatch { unsigned count,after; Range ranges[64]; };
struct NativeAdrenoAbiSyncHostBatchReply { uint64_t covered,bytes,elapsed_us; };
struct Mem {
 bool imported_=true, explicit_sync_=false,explicit_acquire_=false;
 int published=0,acquired=0;
 unsigned size=16384;
 unsigned bytes()const{return size;}
 IOReturn publishForDevice(unsigned,unsigned,bool,bool){++published;return 0;}
 IOReturn acquireDeviceWrites(unsigned,unsigned){++acquired;return 0;}
    bool explicitSync() const {return imported_ && explicit_sync_;}
    bool explicitAcquire() const {return imported_ && explicit_acquire_;}
    void useExplicitSync(bool acquire=false) {if(imported_){explicit_sync_=true;if(acquire)explicit_acquire_=true;}}
};
struct Entry {bool used=true,imported=true,mapped_state=true; uint64_t host_address=0x4000,handle=0,iova=0; Mem memory;};
struct NativeAdrenoUserClient {
 bool open_=true;
 Entry entries[2];
 unsigned entry_count_=2;
 Entry *entryAt(int i){return entries+i;}
 void reportFullscreenImport(uint64_t,uint64_t,uint64_t,uint64_t,int,bool){}
 IOReturn syncHostBatch(const NativeAdrenoAbiSyncHostBatch *,NativeAdrenoAbiSyncHostBatchReply *);
};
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

struct Map {bool writeback=false;Mem *memory;};
bool coherentMapping(bool value){return value;}
bool importedUntouched(Mem*){return false;}
void kernelPublish(Map &m){if(coherentMapping(m.writeback) || importedUntouched(m.memory) || m.memory->explicitSync())return; m.memory->publishForDevice(0,m.memory->bytes(),true,true);}
void kernelAcquire(Map &m){if(coherentMapping(m.writeback) || importedUntouched(m.memory) || m.memory->explicitAcquire())return; m.memory->acquireDeviceWrites(0,m.memory->bytes());}
int main(){
 for(unsigned n:{1u,8u})for(unsigned escaped:{0u,1u})for(unsigned cpuBytes:{4096u,18432000u,18841600u}){
  NativeAdrenoUserClient c;
  auto &a=c.entries[0],&b=c.entries[1];
  a.memory.size=b.memory.size=cpuBytes; a.handle=112;b.handle=119;
  unsigned char sim_cpu=0, sim_gpu=0;
  // The old job published its mapping before the other command registered the same VA.
  // Its retirement path must invalidate when GPU writes become visible.
  Map older{false,&b.memory};kernelPublish(older);assert(b.memory.published==1);
  const int previousAcquire=b.memory.acquired;
  NativeAdrenoAbiSyncHostBatch r{};NativeAdrenoAbiSyncHostBatchReply reply{};
  // Both handles point at the same complete host VA/extent but are different BOs.
  if(!escaped) {
    r.count=n;r.after=2;r.ranges[0]={a.host_address,cpuBytes};
    for(unsigned i=1;i<n;++i)r.ranges[i]={a.host_address+cpuBytes+65536*i,4096};
    assert(c.syncHostBatch(&r,&reply)==0 && reply.covered==1 && reply.bytes==2*cpuBytes);
    assert(a.memory.explicitSync() && b.memory.explicitSync());
    assert(a.memory.explicitAcquire() && b.memory.explicitAcquire());
  }
  kernelAcquire(older);assert((b.memory.acquired==previousAcquire)==!escaped);
  int initialPublications=b.memory.published;
  Map second{false,&b.memory};sim_cpu=83;
  kernelPublish(second);if(b.memory.published!=initialPublications)sim_gpu=sim_cpu;
  int initialAcquires=b.memory.acquired;kernelAcquire(second);
  assert((b.memory.published==initialPublications)==!escaped);
  assert((b.memory.acquired==initialAcquires)==!escaped);
  assert((sim_gpu==sim_cpu)==bool(escaped));
 }
 std::puts("12 alias-reuse cases pass, each checks earlier in-flight retirement and later unregistered submit; v226's exact VA match enrolls both BO handles. A later submit lacking explicit range skips implicit publish/acquire; leaving IOSurface BO implicit preserves both.");
}
