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
