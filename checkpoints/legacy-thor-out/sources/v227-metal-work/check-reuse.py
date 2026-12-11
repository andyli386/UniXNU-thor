"""Replay the connection-scoped identical-range alias case with shipping frontend and actual kernel batch code."""
import re
import runpy
import subprocess
from pathlib import Path
w = Path(__file__).resolve().parent
o = next(d for d in w.parents if (d / "v226-unified/package-v226.py").is_file())
d = o / "v226-unified/device/drivers/PongAdreno/submit"
client = (d / "NativeAdrenoUserClient.cpp").read_text()
memory = (d / "NativeAdrenoMemory.h").read_text()
vm = (d / "NativeAdrenoVm.cpp").read_text()
batch = client[client.index("IOReturn NativeAdrenoUserClient::syncHostBatch("):client.index("IOReturn NativeAdrenoUserClient::attachTimer(")]
flags = "\n".join(re.search(r"^    " + x + r" ?\{[^\n]+", memory,re.M)[0] for x in [r"bool explicitSync\(\) const", r"bool explicitAcquire\(\) const", r"void useExplicitSync\(bool acquire=false\)"])
shall_skip = []
for method in ["explicitSync","explicitAcquire"]:
    pat=r"if\((coherentMapping\(m.writeback\) \|\| importedUntouched\(m.memory\) \|\| m.memory->"+method+r"\(\))\)"
    shall_skip.append(re.search(pat,vm)[1])
submit = (d / "NativeAdrenoSubmit.cpp").read_text()
assert "vm_->acquireImported(job.window_start,job.window_bytes," in submit
assert "vm_->publishMapped(window_start,window_bytes," in submit
kernel = (d / "NativeAdrenoMemory.cpp").read_text()
assert "explicit_sync_=false;explicit_acquire_=false;" in kernel[kernel.index("IOReturn NativeAdrenoMemory::release()"):]
test = r'''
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
@FLAGS@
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
@BATCH@
struct Map {bool writeback=false;Mem *memory;};
bool coherentMapping(bool value){return value;}
bool importedUntouched(Mem*){return false;}
void kernelPublish(Map &m){if(@SKIP0@)return; m.memory->publishForDevice(0,m.memory->bytes(),true,true);}
void kernelAcquire(Map &m){if(@SKIP1@)return; m.memory->acquireDeviceWrites(0,m.memory->bytes());}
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
'''
fixture=test.replace('@BATCH@',batch).replace('@FLAGS@',flags)
for i,s in enumerate(shall_skip):
    fixture=fixture.replace('@SKIP'+str(i)+'@',s)
file=w/'reuse-check.cpp'
file.write_text(fixture)
subprocess.run(['xcrun','clang++','-std=c++17','-fsanitize=address,undefined',file,'-o',w/'reuse-check'],check=True)
subprocess.run([w/'reuse-check'],check=True)
