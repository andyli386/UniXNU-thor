from pathlib import Path
import subprocess
st=Path(__file__).parent.resolve()
root=st.parent.parent
src=(root/'thor-v187-commits/PongPower/ThorPas4Kernel.inc').read_text()
a=src.index('struct PasWindow {')
b=src.index('static bool pasEdgeConfigured()',a)
kernel=src[a:b].replace('__asm__ volatile("dsb sy" ::: "memory");','barriers++;')
shim=r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
constexpr uint64_t pasBase=0x8bc00000, pasBytes=0x13200000;
constexpr unsigned kIOMapAnywhere=1, kIOMapWriteCombineCache=2;
static bool failDesc,failMap;
static unsigned barriers,mapCount,drops;
static uint64_t lastBase;
static uint8_t buf[0x100000];
struct IOMemoryMap {
    uint64_t n;
    uintptr_t getVirtualAddress() {return reinterpret_cast<uintptr_t>(buf);}
    uint64_t getLength() {return n;}
    void release(){++drops;delete this;}
};
struct IODeviceMemory {
    uint64_t n;
    static IODeviceMemory *withRange(uint64_t at,uint64_t bytes) {
        assert(at>=pasBase && bytes<=pasBase+pasBytes-at && !(at%4096));
        assert(bytes<=sizeof(buf)); lastBase=at;
        return failDesc ? nullptr : new IODeviceMemory{bytes};
    }
    IOMemoryMap *map(unsigned opts) {
        assert(opts==3); ++mapCount;memset(buf,0xac,sizeof(buf));
        return failMap ? nullptr : new IOMemoryMap{n};
    }
    void release(){delete this;}
};
'''
test=r'''
int main() {
    PasWindow w{}; uint8_t a[65536];memset(a,0x52,sizeof(a));
    assert(!pasStore(&w,0,a,0) && !pasStore(&w,UINT64_MAX-1,a,8));
    assert(!pasStore(&w,pasBytes,0,1) && !pasStore(&w,pasBytes-2,a,3));
    failDesc=true; assert(!pasStore(&w,0,a,4) && !w.map);failDesc=false;
    failMap=true; assert(!pasStore(&w,0,a,4) && !w.map);failMap=false;
    assert(pasStore(&w,3,a,65536) && lastBase==pasBase && buf[2]==0xac && buf[3]==0x52 && buf[65538]==0x52 && buf[65539]==0xac);
    auto old=mapCount;
    assert(pasStore(&w,42,nullptr,13) && old==mapCount && buf[41]==0x52 && !buf[42] && !buf[54] && buf[55]==0x52);
    assert(pasStore(&w,0xfffe0,a,65536) && lastBase==pasBase+0xff000 && w.map && mapCount==old+1);
    assert(pasStore(&w,pasBytes-7,nullptr,7) && lastBase==pasBase+pasBytes-4096 && w.bytes==4096);
    assert(buf[4088]==0xac && !buf[4089] && !buf[4095]);
    assert(w.file==131072 && w.zero==20 && drops==2 && barriers==2);w.map->release();
    puts("PASS exact PAS physical windows, FAT chunks, last-byte writes, BSS, preserved padding, and mapping-failure paths.");
}
'''
cpp=st/'replay-pas-memory.cpp';cpp.write_text(shim+kernel+test)
subprocess.run(['xcrun','clang++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',cpp,'-o',st/'replay-pas-memory'],check=True)
subprocess.run([st/'replay-pas-memory'],check=True)
