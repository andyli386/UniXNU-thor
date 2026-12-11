#include <CommonCrypto/CommonDigest.h>
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <vector>
#include <string>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#define SHA256_Init CC_SHA256_Init
#define SHA256_Update CC_SHA256_Update
#define SHA256_Final CC_SHA256_Final
#define SHA384_Init CC_SHA384_Init
#define SHA384_Update CC_SHA384_Update
#define SHA384_Final CC_SHA384_Final
#define SHA384_DIGEST_LENGTH CC_SHA384_DIGEST_LENGTH
using SHA256_CTX=CC_SHA256_CTX;
using SHA384_CTX=CC_SHA512_CTX;
#include "ModemFirmwareFat.h"
#include "ThorAdspFirmware.h"
using ThorModemWrite=bool(*)(void*,uint64_t,const uint8_t*,uint32_t);
struct ModemFirmwareProbe {
  unsigned slot,readBudget;
  uint64_t deadline;
  uint8_t fatScratch[4096], transferScratch[16384];
  ThorModemFatMetadata metadata;
};
static uint8_t *fat;
static uint64_t corrupt=UINT64_MAX, truncateAt=UINT64_MAX, now=0;
constexpr uint64_t kModemFirmwareSlotBytes=ThorModemFat::imageSize,NSEC_PER_SEC=1000000000ULL;
constexpr unsigned THOR_MODEM_PREFLIGHT_SLOT=0;
static uint32_t gWifiUfsReady=1;
static void modemFirmwareResetReads(ModemFirmwareProbe &){}
static void clock_interval_to_deadline(int s,uint64_t w,uint64_t *d){*d=now+s*w;}
static uint64_t mach_absolute_time(){return now;}
static bool modemFirmwareSlotRead(void*,uint64_t a,void* dst,uint32_t n){
 if(a>kModemFirmwareSlotBytes || n>kModemFirmwareSlotBytes-a || a+n>truncateAt) return false;
 memcpy(dst,fat+a,n);
 if(corrupt>=a && corrupt-a<n) static_cast<uint8_t*>(dst)[corrupt-a]^=1;
 return true;
}
static void *IOMallocData(size_t n){return calloc(1,n);}
static int modemFirmwareAdmit(ModemFirmwareProbe&){return 0;}
static void modemFirmwareFinish(ModemFirmwareProbe*p){free(p);}
#define IOLog(...) ((void)0)
static uint32_t le32(const uint8_t*p){return ThorModemFat::read32(p);}
#include "ThorAdspFirmwareAccess.inc"
static std::vector<uint8_t> slurp(const std::string& path){
 std::ifstream f(path,std::ios::binary);assert(f.good());
 return {std::istreambuf_iterator<char>(f),std::istreambuf_iterator<char>()};
}
struct Writes { std::vector<uint8_t> image; uint64_t file=0,zero=0; bool reject=false; };
static bool copy(void *ctx,uint64_t offset,const uint8_t *buf,uint32_t n){
 auto &s=*static_cast<Writes*>(ctx);
 if(s.reject || offset>s.image.size() || n>s.image.size()-offset) return false;
 if(buf){memcpy(s.image.data()+offset,buf,n);s.file+=n;}
 else {memset(s.image.data()+offset,0,n);s.zero+=n;}
 return true;
}
int main(int argc,char **argv){
 assert(argc==3);int fd=open(argv[1],O_RDONLY);assert(fd>=0);
 fat=static_cast<uint8_t*>(mmap(nullptr,kModemFirmwareSlotBytes,PROT_READ,MAP_PRIVATE,fd,0));
 assert(fat!=MAP_FAILED);const std::string dir=argv[2];
 const auto mdt=slurp(dir+"/adsp.mdt");uint8_t meta[5404]{};
 assert(thorAdspFirmwareAccess(meta,nullptr,nullptr)==0 && !memcmp(meta,mdt.data(),mdt.size()));
 auto prefix=slurp(dir+"/adsp.b00"),hash=slurp(dir+"/adsp.b25");prefix.insert(prefix.end(),hash.begin(),hash.end());assert(prefix==mdt);
 using namespace ThorAdspFirmware;
 Writes w{std::vector<uint8_t>(size,0xa5)};
 assert(thorAdspFirmwareAccess(nullptr,copy,&w)==0);
 std::vector<uint8_t> expected(size,0xa5);
 for(unsigned i=1;i<=lastLoad;++i){
  const uint8_t *p=meta+52+32*i;const auto a=le32(p+12)-linkBase;const uint32_t n=le32(p+16),m=le32(p+20);
  if(n){char name[20];snprintf(name,sizeof(name),"/adsp.b%02u",i);auto data=slurp(dir+name);assert(n==data.size());memcpy(expected.data()+a,data.data(),n);}
  memset(expected.data()+a+n,0,m-n);
 }
 assert(expected==w.image);printf("verified bytes %llu, zero-fill %llu; eligible gaps preserved\n",w.file,w.zero);
 uint8_t scratch[4096]{};ThorModemFat::Volume v{};v.bytes=kModemFirmwareSlotBytes;v.read=modemFirmwareSlotRead;
 assert(v.open(scratch));Index idx{};assert(find(v,scratch,idx));
 corrupt=v.clusterOffset(idx.mdt.cluster);memset(meta,0x5a,sizeof(meta));
 assert(thorAdspFirmwareAccess(meta,nullptr,nullptr)!=0 && meta[0]==0x5a);
 corrupt=v.clusterOffset(idx.pieces[2].cluster);assert(thorAdspFirmwareAccess(nullptr,copy,&w)!=0);
 corrupt=UINT64_MAX;truncateAt=64;assert(thorAdspFirmwareAccess(meta,nullptr,nullptr)!=0);
 truncateAt=UINT64_MAX;w.reject=true;assert(thorAdspFirmwareAccess(nullptr,copy,&w)!=0);
 gWifiUfsReady=0;assert(thorAdspFirmwareAccess(meta,nullptr,nullptr)==EAGAIN);
 puts("stock directory, secure MDT, file bytes, signed SHA384, relocation, BSS, holes, corrupt metadata/data, short read, rejected destination, readiness: PASS");
 munmap(fat,kModemFirmwareSlotBytes);close(fd);
}
