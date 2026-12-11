// Include the unmodified NativeUfs command state machine and block method. Replace only
// the IOKit descriptor, two locks, hardware port/cache, clock, and diagnostic output.
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "RootTransportLayout.h"
#include "TransferPoll.h"
#include "RootDiagnostics.h"
#include "ModemFirmwareBounds.h"
using UInt64=uint64_t;
using IOReturn=int;
enum {kIOReturnSuccess=0,kIOReturnBadArgument,kIOReturnBusy,kIOReturnError,kIOReturnIOError,
      kIOReturnNotReady,kIOReturnNotWritable,kIOReturnTimeout,kIOReturnUnderrun,kIOReturnUnsupported};
enum {kRootLogicalBlock=512,kIOReturnUnknown=123,kIODirectionIn=1,kIODirectionOut=2,kMicrosecondScale=1000};
constexpr uint8_t kFactoryNvLun=5;
constexpr unsigned kFactoryNvLunBlocks=8192,kFactoryNvBlockBytes=4096;
using IOLock=bool;
static void IOLockLock(IOLock *v){assert(!*v);*v=true;}
static void IOLockUnlock(IOLock *v){assert(*v);*v=false;}
static IOLock hostLock;
alignas(64) static uint8_t dma[kDmaBytes];
static constexpr uint64_t windowBytes=4*kDataMax;
static std::array<uint8_t,2*windowBytes> medium;
static struct Host{
  uintptr_t hc=1;
  uint8_t *virt=dma;
  uint64_t phys=0x10000,blocks=medium.size()/4096,modemFirmwareBlocks=0,factoryNvBlocks=0;
  IOLock *lock=&hostLock;
  bool ready=true,poisoned=false,writable=true,modemFirmwareGptVerified=false;
}gHost;
static UfsRootDiagnostics gRootDiagnostic;
static unsigned issued,failedTransfers,failOpcode,failIndex,mode,doorbell,interruptStatus,opcount[256];
static uint64_t ticks;
static uint64_t mach_absolute_time(){return ticks;}
static void clock_interval_to_deadline(unsigned n,unsigned scale,uint64_t *d){assert(scale==kMicrosecondScale);*d=ticks+n;}
static void IODelay(unsigned n){ticks+=n;}
static void cacheCivac(void*,unsigned){}
static void cacheInvalidate(void*,unsigned){}
static IOReturn recordTransport(IOReturn r,uint32_t){return r;}
static uint32_t read32(uintptr_t,unsigned off){return off==0x58?doorbell:off==0x20?interruptStatus:0;}
static void hostWrite(unsigned off,uint32_t val){
 if(off==0x20){interruptStatus&=~val;return;}
 assert(hostLock && off==0x58 && val==1);
 uint8_t *q=dma+kUcdOffset,*rsp=q+kRspOffset,*cdb=q+16;
 unsigned op=cdb[0];++issued;++opcount[op];
 if(op==failOpcode && opcount[op]==failIndex){
   if(mode==1){interruptStatus=kUfsFatalStatus;return;}
   if(mode==2){doorbell=1;return;}
 }
 auto *w=reinterpret_cast<uint32_t*>(dma);
 w[2]=0;
 rsp[0]=0x21;rsp[2]=q[2];rsp[3]=q[3];rsp[6]=rsp[7]=0;
 const unsigned lba=(uint32_t(cdb[2])<<24)|(uint32_t(cdb[3])<<16)|(uint32_t(cdb[4])<<8)|cdb[5];
 const unsigned n=((unsigned(cdb[7])<<8)|cdb[8])*4096;
 assert(uint64_t(lba)*4096+n<=medium.size());
 if(op==0x2a) memcpy(medium.data()+lba*4096,dma+kDataOffset,n);
 else if(op==0x28) memcpy(dma+kDataOffset,medium.data()+lba*4096,n);
 else assert(op==0x35);
 doorbell=0;interruptStatus=1;
}
#include "RootCommands.h"
static bool transportFailure(const char*){gHost.ready=false;++failedTransfers;return false;}
struct IOMemoryDescriptor {
 std::vector<uint8_t> bytes;
 unsigned direction,shortAt,calls=0;
 size_t copyLimit;
 size_t getLength(){return bytes.size();}unsigned getDirection(){return direction;}
 size_t copied(size_t bytes){assert(hostLock);return ++calls==shortAt?std::min(bytes,copyLimit):bytes;}
 uint64_t readBytes(size_t at,void *out,size_t n){auto take=copied(n);memcpy(out,bytes.data()+at,take);return take;}
 uint64_t writeBytes(size_t at,const void *src,size_t n){auto take=copied(n);memcpy(bytes.data()+at,src,take);return take;}
};
struct IOStorageAttributes{};
struct IOStorageCompletion{void *target,*parameter;void (*action)(void*,void*,IOReturn,uint64_t);};
struct PongUfsBlock{
 bool windowLock=false;
 IOLock *mutex=&windowLock;
 bool online=true;
 struct{uint64_t baseByte=0,size=windowBytes;}window;
 IOReturn doAsyncReadWrite(IOMemoryDescriptor*,UInt64,UInt64,IOStorageAttributes*,IOStorageCompletion*);
};
#include "block-method.inc"
struct Result{unsigned count=0;IOReturn status=kIOReturnUnknown;uint64_t bytes=0;};
static void completion(void *ctx,void *p,IOReturn status,uint64_t bytes){
 auto *r=static_cast<Result*>(ctx);auto *b=static_cast<PongUfsBlock*>(p);
 assert(!hostLock && !b->windowLock);
 ++r->count;r->status=status;r->bytes=bytes;
}
static IOReturn submit(PongUfsBlock &b,IOMemoryDescriptor &d,Result &r,unsigned offset=0){
 IOStorageCompletion c{&r,&b,completion};
 return b.doAsyncReadWrite(&d,offset,d.getLength()/512,nullptr,&c);
}
static void reset(){
 hostLock=false;gHost=Host{};gRootDiagnostic=UfsRootDiagnostics{};issued=failedTransfers=failOpcode=failIndex=mode=doorbell=interruptStatus=0;ticks=0;
 std::fill(std::begin(dma),std::end(dma),0);std::fill(std::begin(opcount),std::end(opcount),0);
 for(size_t i=0;i<medium.size();++i)medium[i]=uint8_t(17+i%233);
}
static void checkOtherWindow(bool healthy){
 PongUfsBlock other;other.window.baseByte=windowBytes;
 IOMemoryDescriptor dst{std::vector<uint8_t>(4096),kIODirectionIn,0,0,0};
 Result r;const unsigned before=issued;
 auto ret=submit(other,dst,r);
 if(healthy){
   assert(ret==0 && r.count==1 && r.status==0 && r.bytes==4096 && issued==before+1);
   assert(std::equal(dst.bytes.begin(),dst.bytes.end(),medium.begin()+windowBytes));
   assert(hostSyncCache()==0 && opcount[0x35]);
 } else{
   assert(ret==kIOReturnNotReady && r.count==0 && issued==before);
   assert(hostSyncCache()==kIOReturnNotReady && issued==before);
 }
}
int main(int argc,char**argv){
 assert(argc==2);bool old=!strcmp(argv[1],"old");unsigned tests=0;
 for(unsigned dir:{kIODirectionIn,kIODirectionOut})for(unsigned at:{1u,2u})
 for(unsigned offset:{0u,1u})for(unsigned shortBytes:{0u,37u,511u,4095u}){
   reset();PongUfsBlock b;Result r;
   unsigned length=kDataMax+8192,start=offset*512,first=kDataMax-start,done=at==2?first:0;
   const auto initial=medium;IOMemoryDescriptor d{std::vector<uint8_t>(length,0xe3),dir,at,0,shortBytes};
   assert(submit(b,d,r,offset)==0 && r.count==1 && r.status==kIOReturnUnderrun);
   assert(r.bytes==done+(!old && dir==kIODirectionIn?shortBytes:0));
   assert(!gHost.poisoned && failedTransfers==unsigned(old) && gHost.ready==!old);
   if(dir==kIODirectionOut){
      assert(opcount[0x2a]==at-1);
      for(size_t i=0;i<medium.size();++i)assert(medium[i]==(i>=start && i<start+done?0xe3:initial[i]));
   }else{
      assert(medium==initial);
      for(size_t i=0;i<length;++i)assert(d.bytes[i]==(i<done+shortBytes?initial[i+start]:0xe3));
   }
   checkOtherWindow(!old);++tests;
 }
 for(unsigned opcode:{0x28u,0x2au,0x35u})for(unsigned fault:{1u,2u}){
   reset();failOpcode=opcode;failIndex=opcode==0x35?1:2;mode=fault;PongUfsBlock b;Result r;
   auto expected=fault==1?kIOReturnIOError:kIOReturnTimeout;
   if(opcode==0x35){assert(hostSyncCache()==expected && !failedTransfers);}
   else{
     IOMemoryDescriptor d{std::vector<uint8_t>(kDataMax+4096,0xfe),opcode==0x28?kIODirectionIn:kIODirectionOut,0,0,0};
     assert(submit(b,d,r)==0 && r.count==1 && r.bytes==kDataMax && r.status==expected && failedTransfers==1);
   }
   assert(!gHost.ready && gHost.poisoned);checkOtherWindow(false);++tests;
 }
 for(unsigned dir:{kIODirectionIn,kIODirectionOut}){
   reset();PongUfsBlock b;Result r;
   IOMemoryDescriptor d{std::vector<uint8_t>(kDataMax+4096,0xee),dir,0,0,0};
   assert(submit(b,d,r)==0 && r.count==1 && r.status==0 && r.bytes==d.getLength());
   checkOtherWindow(true);++tests;
 }
 printf("%s: %u real-method, real-RootCommands cases passed; cross-window I/O and sync tested after every case\n",argv[1],tests);
}
