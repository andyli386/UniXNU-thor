#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <sys/mman.h>
constexpr int kIOMapAnywhere=1,kIOMapInhibitCache=2,kIOMapReadOnly=4;
#define IOLog printf
static unsigned releasedMemory=0,releasedMap=0;
static const char *mode;
static uint8_t *base;
struct IOMemoryMap {
  unsigned getLength(){return !strcmp(mode,"wrong-length") ? 4000 : 4096;}
  uintptr_t getVirtualAddress(){return !strcmp(mode,"null-address") ? 0 : (uintptr_t)base;}
  void release(){++releasedMap;}
} mapping;
struct IODeviceMemory {
  static IODeviceMemory *withRange(uint64_t addr,unsigned len){
    assert(addr==0x0017b000 && len==4096); static IODeviceMemory mem;
    return !strcmp(mode,"no-memory") ? nullptr : &mem;
  }
  IOMemoryMap *map(unsigned opts){
    assert(opts==(kIOMapAnywhere|kIOMapInhibitCache|kIOMapReadOnly));
    return !strcmp(mode,"no-map") ? nullptr : &mapping;
  }
  void release(){++releasedMemory;}
};
#include "pcie.inc"
int main(int argc,char **argv){
  assert(argc==2);mode=argv[1];
  size_t page=16384;
  uint8_t *guard=(uint8_t*)mmap(nullptr,3*page,PROT_NONE,MAP_ANON|MAP_PRIVATE,-1,0);
  assert(guard!=MAP_FAILED);
  if(!strcmp(mode,"valid")){
    assert(!mprotect(guard+page,page,PROT_WRITE|PROT_READ));
    base=guard+page;
    auto *p=(uint32_t*)base;
    p[4/4]=0x80000000;p[0x30/4]=0x21;p[0x28/4]=0x32;p[0x20/4]=0x43;p[0x3c/4]=0x54;
    assert(!mprotect(guard+page,page,PROT_READ));
  } else base=guard;
  thorWifiObservePcieClocks();
  assert(releasedMap==unsigned(strcmp(mode,"no-memory") && strcmp(mode,"no-map")));
  assert(releasedMemory==unsigned(strcmp(mode,"no-memory")!=0));
  assert(!munmap(guard,3*page));
}
