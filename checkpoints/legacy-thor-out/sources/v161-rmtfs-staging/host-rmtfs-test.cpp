#include <cassert>
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <strings.h>
void IOLog(const char *, ...);
void *IOMallocData(size_t);
void IOFreeData(void *, size_t);
extern "C" int pong_ufs_factory_nv(unsigned,uint64_t,void *,uint32_t,uint64_t *) __attribute__((weak_import));
constexpr uint32_t RmtfsNvMiB=1024*1024;
constexpr uint32_t RmtfsNvReadChunk=128*1024;
struct RmtfsStorage {
    const char *path;
    uint32_t expectedBytes;
    uint8_t *shadow=nullptr;
    uint32_t bytes=0,node=0;
    bool open=false;
};
// Thor LUN 5 GPT: modemst1, modemst2, fsg, fsc, in Pong ABI slot order.
// At most 25 MiB of boot-session shadow; the shared DMA lease is separate.
RmtfsStorage rmtfsStorage[]={
    {"/boot/modem_fs1",8*RmtfsNvMiB},
    {"/boot/modem_fs2",8*RmtfsNvMiB},
    {"/boot/modem_fsg",8*RmtfsNvMiB},
    {"/boot/modem_fsc",RmtfsNvMiB},
};
int rmtfsFactoryNvGeometry(unsigned slot, uint64_t &bytes)
{
    bytes=0;
    if(slot>=sizeof rmtfsStorage/sizeof *rmtfsStorage)return EINVAL;
    if(!pong_ufs_factory_nv)return ENXIO;
    const int error=pong_ufs_factory_nv(slot,0,nullptr,0,&bytes);
    if(error)return error;
    return bytes==rmtfsStorage[slot].expectedBytes?0:EIO;
}

int rmtfsFactoryNvPreflight()
{
    for(unsigned slot=0;slot<sizeof rmtfsStorage/sizeof *rmtfsStorage;++slot) {
        uint64_t bytes=0;
        const int error=rmtfsFactoryNvGeometry(slot,bytes);
        if(error) {
            IOLog("ThorRmtfs: factory NV geometry rejected slot=%u errno=%d expected=%u observed=%llu\n",
                slot,error,rmtfsStorage[slot].expectedBytes,(unsigned long long)bytes);
            return error;
        }
    }
    return 0;
}

bool rmtfsLoad(RmtfsStorage &storage)
{
    if(storage.shadow)return true;
    const unsigned slot=unsigned(&storage-rmtfsStorage);
    uint64_t bytes=0;
    int error=rmtfsFactoryNvGeometry(slot,bytes);
    if(error) {
        IOLog("ThorRmtfs: live factory NV unavailable slot=%u errno=%d\n",slot,error);
        return false;
    }
    auto *shadow=static_cast<uint8_t *>(IOMallocData(bytes));
    if(!shadow)return false;

    for(uint64_t done=0;done<bytes;) {
        const uint64_t remaining=bytes-done;
        const uint32_t count=uint32_t(remaining>RmtfsNvReadChunk?RmtfsNvReadChunk:remaining);
        uint64_t observed=0;
        error=pong_ufs_factory_nv(slot,done,shadow+done,count,&observed);
        if(error||observed!=bytes) {
            bzero(shadow,bytes);
            IOFreeData(shadow,bytes);
            IOLog("ThorRmtfs: live factory NV read failed slot=%u errno=%d\n",slot,error?error:EIO);
            return false;
        }
        done+=count;
    }

    storage.bytes=uint32_t(bytes);
    storage.shadow=shadow;
    IOLog("ThorRmtfs: loaded original Thor factory NV slot=%u bytes=%u into RAM shadow\n",slot,storage.bytes);
    return true;
}
constexpr uint64_t MiB = 1024 * 1024;
struct Backend {
    uint64_t slotBytes[4]{8*MiB,8*MiB,8*MiB,MiB};
    size_t nextOffset[4]{};
    unsigned geometry{};
    unsigned requests{};
    unsigned changeSizeAt{};
    unsigned failAt{};
    int queryError{};
};
static Backend backend;
static size_t liveAllocated = 0;
static bool failAllocation = false;
static bool requireZeroOnFree = false;

void IOLog(const char *, ...) {}
void *IOMallocData(size_t bytes)
{
    if (failAllocation) {
        return nullptr;
    }
    auto *data = malloc(bytes);
    assert(data);
    memset(data, 0xa5, bytes);
    liveAllocated += bytes;
    return data;
}
void IOFreeData(void *data, size_t bytes)
{
    assert(bytes <= liveAllocated);
    if (requireZeroOnFree) {
        const auto *contents = static_cast<const unsigned char *>(data);
        for (size_t i = 0; i < bytes; i++) {
            assert(contents[i] == 0);
        }
    }
    liveAllocated -= bytes;
    free(data);
}

extern "C" int
pong_ufs_factory_nv(unsigned slot, uint64_t start, void *dst, uint32_t length, uint64_t *total)
{
    assert(slot < 4 && total);
    if (length == 0) {
        assert(start == 0 && dst == nullptr);
        backend.geometry++;
        if (backend.queryError) {
            return backend.queryError;
        }
        *total = backend.slotBytes[slot];
        return 0;
    }
    assert(dst && length <= RmtfsNvReadChunk && (start % 4096 == 0) && (length % 4096 == 0));
    assert(start <= backend.slotBytes[slot] && length <= backend.slotBytes[slot] - start);
    assert(start == backend.nextOffset[slot]);
    backend.nextOffset[slot] += length;
    backend.requests++;
    if (backend.requests == backend.failAt) {
        return EIO;
    }
    *total = backend.slotBytes[slot] + (backend.requests == backend.changeSizeAt ? 4096 : 0);
    memset(dst, static_cast<int>(slot) + 1, length);
    return 0;
}

static void reset()
{
    requireZeroOnFree = false;
    for (auto &storage : rmtfsStorage) {
        if (storage.shadow) {
            IOFreeData(storage.shadow, storage.bytes);
            storage.shadow = nullptr;
            storage.bytes = 0;
        }
    }
    assert(liveAllocated == 0);
    backend = {};
    failAllocation = false;
}

int main()
{
    assert(rmtfsFactoryNvPreflight() == 0);
    assert(backend.geometry == 4 && backend.requests == 0 && liveAllocated == 0);
    printf("live slot geometry only\n");
    reset();

    for (auto &storage : rmtfsStorage) {
        assert(rmtfsLoad(storage));
        const auto number = &storage - rmtfsStorage;
        assert(storage.bytes == backend.slotBytes[number]);
        assert(storage.shadow[0] == number+1 && storage.shadow[storage.bytes-1] == number+1);
    }
    assert(liveAllocated == 25 * MiB && backend.requests == 200);
    for (auto &storage : rmtfsStorage) {
        assert(rmtfsLoad(storage));
    }
    assert(liveAllocated == 25 * MiB && backend.requests == 200);
    printf("8/8/8/1 MiB, 200 bounded reads, one 25 MiB total RAM shadow\n");
    reset();

    uint64_t invalid = -1;
    assert(rmtfsFactoryNvGeometry(4, invalid) == EINVAL && invalid == 0);
    assert(backend.geometry == 0);
    backend.slotBytes[0] = 4*MiB;
    assert(rmtfsFactoryNvPreflight() == EIO);
    assert(!rmtfsLoad(rmtfsStorage[0]));
    assert(backend.requests == 0 && liveAllocated == 0);
    printf("invalid slot and Pong-sized partition rejected\n");
    reset();

    backend.slotBytes[3] += 4096;
    assert(rmtfsFactoryNvPreflight() == EIO);
    assert(backend.geometry == 4 && backend.requests == 0);
    printf("oversized fsc slot rejected\n");
    reset();

    backend.queryError = ENXIO;
    assert(rmtfsFactoryNvPreflight() == ENXIO);
    assert(!rmtfsLoad(rmtfsStorage[1]));
    assert(backend.requests == 0 && liveAllocated == 0);
    printf("unavailable backend fails closed\n");
    reset();

    backend.changeSizeAt = 2;
    requireZeroOnFree = true;
    assert(!rmtfsLoad(rmtfsStorage[1]));
    assert(rmtfsStorage[1].shadow == nullptr && rmtfsStorage[1].bytes == 0);
    assert(liveAllocated == 0 && backend.requests == 2);
    printf("mid-read size change cleans unpublished buffer\n");
    reset();

    backend.failAt = 2;
    requireZeroOnFree = true;
    assert(!rmtfsLoad(rmtfsStorage[2]));
    assert(rmtfsStorage[2].shadow == nullptr && rmtfsStorage[2].bytes == 0);
    assert(liveAllocated == 0 && backend.requests == 2);
    printf("partial transfer failure cleans unpublished buffer\n");
    reset();

    failAllocation = true;
    assert(!rmtfsLoad(rmtfsStorage[3]));
    assert(backend.requests == 0 && liveAllocated == 0);
    printf("allocation failure prevents payload reads\n");
    reset();
    printf("Thor RMTFS NV shadow: 8 checks passed\n");
}
