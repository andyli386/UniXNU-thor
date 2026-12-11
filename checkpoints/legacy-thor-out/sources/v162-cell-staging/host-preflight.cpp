#include <assert.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define THOR_MODEM_METADATA_SIZE 0x10000u
#define THOR_MODEM_RMTFS_SIZE 0x280000u
static uint64_t thor_modem_metadata_dma;
static uint64_t thor_modem_rmtfs_dma;
#include "accessor.inc"

static unsigned queries, reads, freed, passes, slots;
static unsigned failedSlot = 9;
static unsigned failure;
static bool allocFail;

extern "C" bool thor_modem_dma_lease(unsigned, uint64_t, uint64_t *) __attribute__((weak_import));
#include "consumer.inc"

static void IOLog(const char *fmt, ...)
{
    passes += strstr(fmt, "read-only-preflight-pass") != nullptr;
    slots += strstr(fmt, "slot-verified") != nullptr;
}

static void *IOMallocData(unsigned bytes)
{
    assert(bytes == 4096);
    return allocFail ? nullptr : calloc(1, bytes);
}

static void IOFreeData(void *scratch, unsigned bytes)
{
    assert(bytes == 4096);
    for(unsigned i=0; i<bytes; ++i) assert(!static_cast<unsigned char *>(scratch)[i]);
    free(scratch);
    ++freed;
}

#include "preflight.inc"

extern "C" int pong_ufs_factory_nv(unsigned slot, uint64_t offset, void *dst, uint32_t count, uint64_t *bytes)
{
    assert(slot == queries - (count != 0));
    const uint64_t size = (slot < 3 ? 8u : 1u) << 20;
    *bytes = size;
    if(!count) {
        assert(!dst && !offset);
        ++queries;
        if(slot == failedSlot && failure == 1) *bytes = size + 4096;
        if(slot == failedSlot && failure == 2) return 5;
        return 0;
    }
    assert(count == 4096 && dst && offset == ((reads % 2) ? size - count : 0));
    for(unsigned i=0; i<count; ++i) assert(!static_cast<unsigned char *>(dst)[i]);
    ++reads;
    memset(dst, 0xD7, count);
    if(slot == failedSlot && failure == 3) return 5;
    if(slot == failedSlot && failure == 4) *bytes = size - 4096;
    return 0;
}

static void check(unsigned q, unsigned r, unsigned f, unsigned p, unsigned s)
{
    assert(queries == q && reads == r && freed == f && passes == p && slots == s);
    queries = reads = freed = passes = slots = 0;
}

int main()
{
    uint64_t address = 1;
    assert(!thor_modem_dma_lease(0, 0x10000, nullptr));
    assert(!thor_modem_dma_lease(0, 0x10000, &address) && !address);
    thor_modem_metadata_dma = 0xfed14000;
    assert(thor_modem_dma_lease(0, 0x10000, &address) && address == 0xfed14000);
    assert(!thor_modem_dma_lease(2, 0x10000, &address) && !address);
    assert(!thor_modem_dma_lease(0, 0x1000, &address) && !address);
    pong_thor_rmtfs_preflight();
    check(0, 0, 0, 0, 0);
    thor_modem_rmtfs_dma = 0xfed24000;
    assert(thor_modem_dma_lease(1, 0x280000, &address) && address == 0xfed24000);
    assert(!thor_modem_dma_lease(1, 0x10000, &address) && !address);
    allocFail = true;
    pong_thor_rmtfs_preflight();
    check(0, 0, 0, 0, 0);
    allocFail = false;
    pong_thor_rmtfs_preflight();
    check(4, 8, 1, 1, 4);
    failedSlot = 2;
    for(failure=1; failure<=4; ++failure) {
        pong_thor_rmtfs_preflight();
        check(3, 4 + (failure >= 3), 1, 0, 2);
    }
    puts("PASS DMA null, missing, kind, length, and exact leases. PASS eight bounded reads and NV scratch wiping. PASS five failure paths.");
}
