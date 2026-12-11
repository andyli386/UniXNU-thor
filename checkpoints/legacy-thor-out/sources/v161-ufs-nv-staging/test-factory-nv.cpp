#include <cassert>
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <vector>
#include <utility>
static constexpr unsigned kFactoryNvLun = 5;
static constexpr uint64_t kFactoryNvLunBlocks = 8192;
static constexpr uint32_t kFactoryNvBlockBytes = 4096;
static constexpr uint32_t kDataMax = 131072, kDataOffset = 0;
using IOReturn = int;
enum { kIOReturnSuccess, kIOReturnNotReady };
static uint32_t gWifiUfsReady = 1;
static uint8_t bounce[kDataMax];
static uint8_t media[kFactoryNvLunBlocks * kFactoryNvBlockBytes];
static std::vector<std::pair<uint64_t,uint32_t>> reads;
static unsigned queries = 0;
static bool busy = false;
static uint64_t reject = UINT64_MAX;
static uint32_t advertisedBlocks = kFactoryNvLunBlocks;
struct Host {
    unsigned guard = 0;
    unsigned *lock = &guard;
    bool ready = true, poisoned = false;
    uint64_t factoryNvBlocks = 0;
    uint8_t *virt = bounce;
};
static Host gHost;
static void IOLockLock(unsigned *l) { assert(l && (*l)++ == 0); }
static void IOLockUnlock(unsigned *l) { assert(l && --(*l) == 0); }
static void IOLog(const char *, ...) { assert(gHost.guard == 1); }
static uint32_t loadBe32(const uint8_t *p) {
    return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
static void putBe32(uint8_t *p, uint32_t n) {
    for (unsigned i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>(n >> (24 - 8*i));
}
static IOReturn hostScsi(uint8_t lun, const uint8_t *c, unsigned len, bool tohost, uint32_t size,
                        uint32_t us, uint32_t *scsi) {
    assert(gHost.guard == 1 && lun == 5 && us == 200000 && scsi);
    ++queries;
    if (busy) return kIOReturnNotReady;
    if (!c[0]) {
        assert(len == 6 && !tohost && !size);
    } else {
        assert(c[0] == 0x25 && len == 10 && tohost && size == 8);
        putBe32(bounce, advertisedBlocks - 1);
        putBe32(bounce + 4, kFactoryNvBlockBytes);
    }
    return kIOReturnSuccess;
}
static IOReturn hostRead4kLocked(uint8_t lun, uint64_t lba, uint32_t blocks) {
    assert(gHost.guard == 1 && lun == 5 && gHost.factoryNvBlocks == kFactoryNvLunBlocks);
    assert(blocks && lba + blocks <= kFactoryNvLunBlocks && blocks * 4096 <= sizeof(bounce));
    reads.emplace_back(lba, blocks);
    if (lba == reject) return kIOReturnNotReady;
    memcpy(bounce, media + lba * 4096, blocks * 4096);
    return kIOReturnSuccess;
}
static uint32_t le32 (const uint8_t *at)
{
  return uint32_t (at[0]) | (uint32_t (at[1]) << 8) | (uint32_t (at[2]) << 16) | (uint32_t (at[3]) << 24);
}

static uint64_t le64 (const uint8_t *at)
{
  return uint64_t (le32 (at)) | (uint64_t (le32 (at + 4)) << 32);
}

// GPT uses the reflected IEEE CRC32 polynomial. The header CRC field is zero
// during its own checksum; array CRC covers exactly count * entrySize bytes.
static uint32_t rootCrc32 (const uint8_t *data, size_t bytes, bool header = false)
{
  uint32_t crc = 0xffffffffU;
  for (size_t i = 0; i < bytes; ++i) {
    crc ^= header && i >= 16 && i < 20 ? 0 : data[i];
    for (unsigned bit = 0; bit < 8; ++bit)
      crc = (crc >> 1) ^ (0xedb88320U & (0U - (crc & 1)));
  }
  return ~crc;
}

static bool rootEntryUsed (const uint8_t *entry)
{
  uint8_t used = 0;
  for (unsigned i = 0; i < 16; ++i) used |= entry[i];
  return used != 0;
}

#include "FactoryNvLayout.h"
#include "FactoryNvAccess.h"
static void reset() {
    gFactoryNvVerified = gFactoryNvReportedError = false;
    gHost.factoryNvBlocks = 0;
    gHost.ready = true;
    gHost.poisoned = false;
    gWifiUfsReady = 1;
    busy = false;
    advertisedBlocks = kFactoryNvLunBlocks;
    reject = UINT64_MAX;
    reads.clear();
    queries = 0;
}
static void putLe32(uint8_t *p, uint32_t n) {
    for (unsigned i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>(n >> (8*i));
}
int main(int argc, char **argv) {
    assert(argc == 2);
    std::ifstream input(argv[1], std::ios::binary);
    assert(input.read(reinterpret_cast<char *>(media), sizeof(media)));
    uint64_t bytes = 100;
    static uint8_t out[kDataMax];

    assert(factoryNvAccess(4, 0, nullptr, 0, &bytes) == EINVAL && !bytes);
    assert(factoryNvAccess(0, 1, nullptr, 0, &bytes) == EINVAL);
    assert(factoryNvAccess(0, 0, out, 0, &bytes) == EINVAL);
    assert(factoryNvAccess(0, 0, out, kDataMax + 1, &bytes) == EINVAL);
    assert(factoryNvAccess(3, 1024 * 1024 - 1, out, 2, &bytes) == EINVAL);
    assert(factoryNvAccess(3, UINT64_MAX, out, 1, &bytes) == EINVAL);
    assert(factoryNvAccess(3, 0, out, 1, nullptr) == EINVAL);
    assert(!queries && reads.empty());

    gWifiUfsReady = 0;
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == ENXIO && !queries);
    reset();
    gHost.poisoned = true;
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == ENXIO && !queries);
    reset();
    busy = true;
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == ENXIO && queries == 1 && reads.empty());
    reset();
    advertisedBlocks--;
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == ENXIO && queries == 2 && reads.empty());

    reset();
    assert(!factoryNvAccess(0, 0, nullptr, 0, &bytes) && bytes == 8 * 1024 * 1024);
    assert((reads == decltype(reads){{1,1},{8191,1},{2,1},{8187,1}}));
    for (unsigned slot = 1; slot < 4; ++slot) {
        assert(!factoryNvAccess(slot, 0, nullptr, 0, &bytes));
        assert(bytes == (slot < 3 ? 8 : 1) * 1024 * 1024);
    }
    assert(queries == 2 && reads.size() == 4);
    uint8_t *sim = media + 6400 * 4096;
    for (unsigned i = 0; i <= kDataMax; ++i) sim[i] = uint8_t(i % 251);
    assert(!factoryNvAccess(3, 1, out, kDataMax, &bytes));
    assert(bytes == 1024 * 1024 && !memcmp(out, sim + 1, kDataMax));
    assert((reads[4] == std::make_pair(uint64_t(6400), uint32_t(32))));
    assert((reads[5] == std::make_pair(uint64_t(6432), uint32_t(1))));
    assert(!factoryNvAccess(3, bytes - 1, out, 1, &bytes));
    assert((reads.back() == std::make_pair(uint64_t(6655), uint32_t(1))));

    reset();
    media[4096 + 16] ^= 1;
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == EIO && !gHost.factoryNvBlocks && reads.size() == 1);
    media[4096 + 16] ^= 1;
    reset();
    uint8_t *mirror = media + 8191 * 4096;
    mirror[56] ^= 1;
    putLe32(mirror + 16, rootCrc32(mirror, 92, true));
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == EIO && reads.size() == 2);
    mirror[56] ^= 1;
    putLe32(mirror + 16, rootCrc32(mirror, 92, true));

    reset();
    media[8187 * 4096 + 128] ^= 1;
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == EIO && reads.size() == 4);
    media[8187 * 4096 + 128] ^= 1;
    reset();
    media[2 * 4096 + 128] ^= 1;
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == EIO && reads.size() == 3);
    media[2 * 4096 + 128] ^= 1;

    reset();
    const size_t slotFsg = 2 * 4096 + 4 * 128;
    media[slotFsg + 32] ^= 1;
    uint8_t *front = media + 4096;
    putLe32(front + 88, rootCrc32(media + 2 * 4096, 4096));
    putLe32(mirror + 88, le32(front + 88));
    putLe32(front + 16, rootCrc32(front, 92, true));
    putLe32(mirror + 16, rootCrc32(mirror, 92, true));
    assert(factoryNvAccess(0, 0, nullptr, 0, &bytes) == EIO && reads.size() == 3);
    puts("PASS exact live Thor GPT, zero payload reads for metadata, 4 slot sizes, 128 KiB unaligned bounded transfers, malformed headers/mirrors/entries, request and transport rejection");
}
