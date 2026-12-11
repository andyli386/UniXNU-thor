#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <vector>
#include <utility>
#include <algorithm>
using IOByteCount = uint64_t;
constexpr unsigned kIOMemoryMapperNone = 2;
struct IOMemoryDescriptor {
    uint64_t length;
    std::vector<std::pair<uint64_t, uint64_t>> runs;
    uint64_t getLength() const {return length;}
    uint64_t getPhysicalSegment(uint64_t offset,uint64_t *available,unsigned kind) const {
        if(kind != kIOMemoryMapperNone) std::abort();
        for (const auto &[address, size]: runs) {
            if (offset < size) {*available = size - offset;return address == 0 ? 0 : address + offset;}
            offset -= size;
        }
        *available = 0;
        return 0;
    }
};
// The DPU inherits a 32-bit source address and one fixed row pitch from firmware.
// Query the wired pixel descriptor directly. A GPU VA or a contiguous kernel VA
// says nothing about the DPU identity stream. There are no MMIO operations here.
static const char *
thorScanoutBacking(IOMemoryDescriptor *memory, uint64_t offset, uint32_t width,
    uint32_t height, uint32_t pitch, uint64_t &linear)
{
	linear = 0;
	const uint64_t rowBytes = static_cast<uint64_t>(width) * 4;
	if (!memory || !width || !height || rowBytes > pitch) return "invalid-layout";
	const uint64_t bytes = static_cast<uint64_t>(height - 1) * pitch + rowBytes;
	if (offset > memory->getLength() || bytes > memory->getLength() - offset) return "out-of-bounds";

	uint64_t first = 0;
	for (unsigned i = 0; i < 8; ++i) {
		IOByteCount available = 0;
		const uint64_t address = memory->getPhysicalSegment(offset + linear, &available, kIOMemoryMapperNone);
		if (!address || !available) return "unresolved";
		if (linear && address != first + linear) return "fragmented";
		if (!linear) first = address;
		if (first > UINT32_MAX || bytes - 1 > UINT32_MAX - first) return "outside-32bit";
		const uint64_t left = bytes - linear;
		linear += available < left ? available : left;
		if (linear == bytes) return "linear-32bit";
	}
	return "segment-limit";
}

static void expect(const char *name, IOMemoryDescriptor *m,uint64_t offset,uint32_t width,uint32_t height,uint32_t pitch,const char *wanted,uint64_t linear) {
    uint64_t actual=UINT64_MAX;
    const char *state=thorScanoutBacking(m,offset,width,height,pitch,actual);
    if(strcmp(state,wanted) || actual !=linear) { std::fprintf(stderr,"%s got %s %llu\n",name,state,(unsigned long long)actual);std::abort(); }
    std::printf("PASS %s\n",name);
}
int main() {
    constexpr uint64_t bytes=3199ULL*5888+5760;
    IOMemoryDescriptor native{4096+bytes,{{0x90000000,4096+bytes}}};
    expect("padded 5888 descriptor after state page", &native,4096,1440,3200,5888,"linear-32bit",bytes);
    expect("out-of-bounds tail", &native,4097,1440,3200,5888,"out-of-bounds",0);
    expect("non BGRA sized row", &native,0,1440,3200,5759,"invalid-layout",0);
    expect("zero height", &native,0,1440,0,5888,"invalid-layout",0);
    expect("missing wrapped descriptor", nullptr,0,1440,3200,5888,"invalid-layout",0);
    IOMemoryDescriptor fragmented{8192,{{0x10000,4096},{0x80000,4096}}};
    expect("endpoint adjacent test detects fragmentation",&fragmented,0,1024,2,4096,"fragmented",4096);
    IOMemoryDescriptor adjacent{8192,{{0x10000,4096},{0x11000,4096}}};
    expect("descriptor divides contiguous physical memory",&adjacent,0,1024,2,4096,"linear-32bit",8192);
    IOMemoryDescriptor edge{8192,{{0xfffff000,8192}}};
    expect("last byte exactly at 32-bit ceiling", &edge,0,1024,1,4096,"linear-32bit",4096);
    expect("32-bit address wrap", &edge,0,1024,2,4096,"outside-32bit",0);
    IOMemoryDescriptor high{8192,{{0x100000000ULL,8192}}};
    expect("high physical range", &high,0,1024,1,4096,"outside-32bit",0);
    IOMemoryDescriptor zero{8192,{{0,8192}}};
    expect("missing physical segment", &zero,0,1024,1,4096,"unresolved",0);
    IOMemoryDescriptor many{9*4096,{}};
    for(unsigned i=0;i<9;i++) many.runs.push_back({0x10000+i*4096,4096});
    expect("bounded scan of adjacent segments", &many,0,1024,9,4096,"segment-limit",8*4096);
}
