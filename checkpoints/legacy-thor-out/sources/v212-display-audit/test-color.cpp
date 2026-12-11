#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include <string>
#include <random>
#include <sys/mman.h>
#include <unistd.h>

static std::vector<std::string> records;
static unsigned sources;
struct MiniIOSurface {
    unsigned sid;
    struct { unsigned pixelFormat, bytesPerRow, width, height; } info;
    const uint8_t *data;
    bool valid;
    const uint8_t *pixels() const { ++sources; return data; }
};
static bool canDrawLinearBGRA(const MiniIOSurface *s) { return s->valid; }
static void IOLog(const char *fmt, ...) {
    char buf[400]; va_list ap; va_start(ap,fmt); vsnprintf(buf,sizeof buf,fmt,ap); va_end(ap);
    records.emplace_back(buf);
}
namespace original {
#include "color-original.inc"
}
namespace candidate {
#include "color-candidate.inc"
}

int main() {
    std::vector<uint8_t> bytes(5888u*3200);
    MiniIOSurface s{49,{0x42475241,5888,1440,3200},bytes.data(),true};
    std::mt19937 rng(939293);
    unsigned base=0,opt=0;
    bool saturated=false;
    unsigned outputs=0;
    for (unsigned n=0;n<5000;++n) {
        s.valid=rng()%8!=0;
        s.info.bytesPerRow=rng()%2==0?5888:5760;
        const bool purple=n%11==0;
        for(unsigned y=1;y<5;++y)for(unsigned x=1;x<5;++x) {
            auto *p=bytes.data()+size_t(s.info.height)*y/5*s.info.bytesPerRow+size_t(s.info.width)*x/5*4;
            p[0]=purple?240:0; p[1]=0; p[2]=purple?240:0; p[3]=(rng()%255);
        }
        records.clear(); sources=0;
        original::reportGpuSourceColor(&s,n); base+=sources;
        const auto before=records;
        records.clear(); sources=0;
        candidate::reportGpuSourceColor(&s,n); opt+=sources;
        assert(before==records);
        if(saturated && s.valid) assert(sources==0);
        if(!before.empty() && s.valid && ++outputs==20) saturated=true;
    }
    assert(saturated && base>opt && outputs==20);
    size_t page=(size_t)getpagesize();
    void *guard=mmap(nullptr,page,PROT_NONE,MAP_PRIVATE|MAP_ANON,-1,0);
    assert(guard!=MAP_FAILED);
    s.valid=true; s.data=(uint8_t*)guard;
    candidate::reportGpuSourceColor(&s,6000); // Any unexpected read would fault.
    assert(!munmap(guard,page));
    printf("5000 ARM64 differential calls, all emitted bytes equal; original=%u candidate=%u sampled linear frames; exhausted diagnostics never touch a PROT_NONE source.\n",base,opt);
}
