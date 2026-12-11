#include "QcomSmem.h"
#include "QcomSmp2p.h"

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>

enum {
    REGION = 0x200000,
    TOC = REGION - 0x1000,
    PART = 0x4000,
    PART_SIZE = 0x28000,
    ENTRY = PART + 32,
    SIGNAL = ENTRY + 16,
};

static uint8_t *fixture;
static unsigned count;

static void wr(uint32_t at, uint32_t val)
{
    memcpy(fixture + at, &val, sizeof(val));
}

static void setup(void)
{
    assert(!mprotect(fixture, REGION, PROT_READ | PROT_WRITE));
    memset(fixture, 0, REGION);
    wr(TOC, 0x434f5424);
    wr(TOC + 4, 1);
    wr(TOC + 8, 1);
    wr(TOC + 32, PART);
    wr(TOC + 36, PART_SIZE);
    wr(TOC + 44, 1 << 16);
    wr(TOC + 48, 8);
    wr(PART, 0x54525024);
    wr(PART + 4, 1 << 16);
    wr(PART + 8, PART_SIZE);
    wr(PART + 12, 32 + 16 + 40);
    wr(PART + 16, PART_SIZE);
    wr(ENTRY, (435u << 16) | 0xa5a5u);
    wr(ENTRY + 4, 40);
    wr(SIGNAL, QCOM_SMP2P_MAGIC);
    wr(SIGNAL + 4, 0x101);
    wr(SIGNAL + 8, 1);
    wr(SIGNAL + 12, (1u << 16) | 16);
    memcpy(fixture + SIGNAL + 20, "slave-kernel", 13);
    wr(SIGNAL + 36, 2);
}

static void outcome(const char *name, int expected, uint32_t expected_ready)
{
    const QcomSmem smem = {fixture, REGION};
    uint32_t ready = UINT32_MAX;
    assert(!mprotect(fixture, REGION, PROT_READ));
    const int rc = qcom_smem_mss_ready(&smem, &ready);
    if (rc != expected || ready != expected_ready) {
        fprintf(stderr, "%s: rc=%d ready=%u expected %d/%u\n",
            name, rc, ready, expected, expected_ready);
        assert(0);
    }
    ++count;
}

enum { CACHED_ENTRY = PART + PART_SIZE - 64, CACHED_SIGNAL = CACHED_ENTRY - 64 };

static void setup_cached(void)
{
    setup();
    wr(TOC + 48, 64);
    wr(PART + 12, 32);
    wr(PART + 16, PART_SIZE - 128);
    wr(CACHED_ENTRY, (435u << 16) | 0xa5a5u);
    wr(CACHED_ENTRY + 4, 64);
    wr(CACHED_ENTRY + 8, 24);
    memcpy(fixture + CACHED_SIGNAL, fixture + SIGNAL, 40);
}

int main(void)
{
    fixture = mmap(NULL, REGION, PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANON, -1, 0);
    assert(fixture != MAP_FAILED);
    setup(); outcome("ready", QcomSmemOk, 1);
    setup(); wr(SIGNAL + 36, 1); outcome("ignore bit0", QcomSmemOk, 0);
    setup(); wr(SIGNAL + 32, 0x11223300); outcome("padding after NUL", QcomSmemOk, 1);
    setup(); wr(SIGNAL + 32, 0x00000078); outcome("prefix alone", QcomSmemNoSignal, 0);
    setup(); wr(TOC + 4, 2); outcome("unknown TOC", QcomSmemNoTable, 0);
    setup(); wr(TOC + 44, 2 << 16); outcome("wrong peer", QcomSmemNoPartition, 0);
    setup(); wr(TOC + 32, TOC - 8); outcome("partition beyond map", QcomSmemBadPartition, 0);
    setup(); wr(PART + 12, PART_SIZE + 4); outcome("free mark beyond partition", QcomSmemBadPartition, 0);
    setup(); wr(ENTRY, (428u << 16) | 0xa5a5u); outcome("outbound-only", QcomSmemMissing, 0);
    setup(); wr(ENTRY + 4, UINT32_MAX); outcome("item wraparound", QcomSmemCorrupt, 0);
    setup(); wr(ENTRY + 8, 1 << 16); outcome("unaligned item", QcomSmemCorrupt, 0);
    setup(); wr(ENTRY + 8, 41); outcome("invalid data padding", QcomSmemCorrupt, 0);
    setup(); wr(ENTRY + 8, 1); outcome("truncated populated entry", QcomSmemInvalidSignal, 0);
    setup(); wr(SIGNAL + 4, 0); outcome("version not published", QcomSmemUnpublished, 0);
    setup(); wr(SIGNAL + 8, 1 << 16); outcome("reverse PID direction", QcomSmemInvalidSignal, 0);
    setup(); wr(SIGNAL + 12, (17u << 16) | 16); outcome("entry-count overflow", QcomSmemInvalidSignal, 0);
    setup(); wr(SIGNAL + 12, 16); outcome("no signal yet", QcomSmemNoSignal, 0);
    setup();
    wr(PART + 12, 32 + 16 + 60);
    wr(ENTRY + 4, 60);
    wr(SIGNAL + 12, (2u << 16) | 16);
    memcpy(fixture + SIGNAL + 40, fixture + SIGNAL + 20, 20);
    outcome("ambiguous duplicated entry", QcomSmemInvalidSignal, 0);
    setup_cached(); outcome("cached ready", QcomSmemOk, 1);
    setup_cached(); wr(CACHED_SIGNAL + 36, 1); outcome("cached ready clear", QcomSmemOk, 0);
    setup_cached(); wr(CACHED_ENTRY, (428u << 16) | 0xa5a5u); outcome("cached miss", QcomSmemMissing, 0);
    setup_cached(); wr(CACHED_ENTRY + 4, 68); outcome("cached data below free mark", QcomSmemCorrupt, 0);
    setup_cached(); wr(PART + 16, PART_SIZE - 32); outcome("short cached header", QcomSmemCorrupt, 0);
    setup_cached(); wr(CACHED_ENTRY + 8, 65); outcome("invalid cached padding", QcomSmemCorrupt, 0);
    setup_cached(); wr(CACHED_ENTRY + 4, 63); outcome("unaligned cached data", QcomSmemCorrupt, 0);
    setup_cached(); wr(CACHED_ENTRY, 0); outcome("bad cached canary", QcomSmemCorrupt, 0);
    setup(); wr(ENTRY, 0); outcome("uncached corruption never falls back", QcomSmemCorrupt, 0);
    setup();
    assert(!munmap(fixture, REGION));
    printf("Passed %u SMEM cases using protected read-only snapshots\n", count);
    return 0;
}
