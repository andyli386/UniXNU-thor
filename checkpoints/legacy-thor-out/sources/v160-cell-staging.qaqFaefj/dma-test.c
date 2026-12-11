#include <assert.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef void *DTEntry;
enum { kSuccess = 1 };
static const char *names[] = {
    "pong-modem-metadata", "pong-rmtfs-dma", "pong-audio-dma", "pong-usb-dma",
};
static struct {
    unsigned int size;
    unsigned char raw[20];
} props[4];

static int SecureDTGetProperty(DTEntry chosen, const char *name, const void **property,
    unsigned int *size)
{
    assert(!chosen);
    for (unsigned i = 0; i < 4; ++i) {
        if (!strcmp(name, names[i]) && props[i].size) {
            *property = &props[i].raw[4];
            *size = props[i].size;
            return kSuccess;
        }
    }
    return 0;
}
static unsigned pong_ram_range_count;
static struct { uint64_t start, end; } pong_ram_ranges[1];
static char logged[250];

static int capture(const char *format, ...)
{
    va_list ap;
    va_start(ap, format);
    int result = vsnprintf(logged, sizeof(logged), format, ap);
    va_end(ap);
    return result;
}
#define printf capture
#include "modem-dma.c.in"
#undef printf

static void prop(unsigned i, uint64_t start, uint64_t length)
{
    uint64_t values[] = {start, length};
    props[i].size = 16;
    memcpy(props[i].raw + 4, values, sizeof(values));
}

static void setup(void)
{
    memset(props, 0, sizeof(props));
    pong_ram_range_count = 0;
    prop(0, 0x80ad1000, 0x10000);
    prop(1, 0x88f00000, 0x280000);
}
static void expect(const char *expected)
{
    static const uint32_t cell[28] = {
        0x4c434854, 1, 0, 4, 0x80900000, 0x200000, 0x8b900000, 0x10000,
        0x8b910000, 0xa000, 0x8bc00000, 0x13200000,
    };
    thor_modem_dma_preflight(NULL, cell);
    if (!strstr(logged, expected)) {
        fprintf(stderr, "%s missing in %s\n", expected, logged);
        assert(0);
    }
}
int main(void)
{
    setup(); prop(0, 0x87fa0000, 0x10000);
    expect("dma=validated");  /* disjoint from real SMEM */
    setup(); expect("dma=rejected invalid_mask=0x0 overlap_mask=0x1");
    setup(); prop(0, 0x87fa0000, 0x10000); props[1].size = 0;
    expect("dma=unavailable missing_mask=0x2");
    setup(); props[0].size = 0; prop(1, 0, 0);
    expect("dma=unavailable missing_mask=0x3");
    setup(); prop(0, 0x88000001, 0x10000);
    expect("dma=rejected invalid_mask=0x1");
    setup(); prop(0, 0x88000000, 0x1000);
    expect("dma=rejected invalid_mask=0x1");
    setup(); prop(0, 0, 0x10000);
    expect("dma=rejected invalid_mask=0x1");
    setup(); props[0].size = 8;
    expect("dma=rejected invalid_mask=0x1");
    setup(); prop(0, 0xffff0000, 0x10000);
    expect("dma=validated");
    setup(); prop(0, 0xffff1000, 0x10000);
    expect("dma=rejected invalid_mask=0x1");
    setup(); prop(0, UINT64_MAX - 0xfff, 0x10000);
    expect("dma=rejected invalid_mask=0x1");
    setup(); prop(0, 0x88f00000, 0x10000);
    expect("dma=rejected invalid_mask=0x0 overlap_mask=0x3");
    setup(); prop(0, 0x87fa0000, 0x10000); prop(2, 0x87fa0000, 0x10000);
    expect("dma=rejected invalid_mask=0x0 overlap_mask=0x5");
    setup(); prop(0, 0x87fa0000, 0x10000); prop(3, 0x88f10000, 0x8000);
    expect("dma=rejected invalid_mask=0x0 overlap_mask=0xa");
    setup(); prop(0, 0x87fa0000, 0x10000); prop(2, 0, 0x10000);
    expect("dma=rejected invalid_mask=0x4");
    setup(); prop(0, 0x87fa0000, 0x10000); prop(1, 0x8b900000, 0x280000);
    expect("dma=rejected invalid_mask=0x0 overlap_mask=0x2");
    setup(); prop(0, 0x87fa0000, 0x10000); prop(1, 0x8bb00000, 0x280000);
    expect("dma=rejected invalid_mask=0x0 overlap_mask=0x2");
    setup(); prop(0, 0x87fa0000, 0x10000);
    pong_ram_range_count = 1;
    pong_ram_ranges[0].start = 0x88f20000;
    pong_ram_ranges[0].end = 0x88f50000;
    expect("dma=rejected invalid_mask=0x0 overlap_mask=0x2");
    puts("18 low-DMA lease checks passed");
}
