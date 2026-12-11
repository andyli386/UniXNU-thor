#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define SECURITY_READ_ONLY_LATE(x) x
#define PAGE_SHIFT 12
#define PAGE_MASK 4095u
enum { kSuccess };
typedef void *DTEntry;
typedef struct { struct { uint64_t v_baseAddr,v_rowBytes,v_height; } Video; } boot_args;
struct pong_ram_range { uint64_t start, end, first_page; };
static struct pong_ram_range pong_ram_ranges[8];
static unsigned pong_ram_range_count;
static uint64_t pong_ram_bytes;
struct prop { const char *name; void *data; unsigned size; };
static struct prop props[12];
static unsigned count;

static void dt_add(const char *name, void *data, unsigned size) {
    props[count++]=(struct prop){name,data,size};
}
static int SecureDTLookupEntry(DTEntry parent, const char *path, DTEntry *out) {
    (void)parent;
    if (strcmp(path, "/chosen")) return -1;
    *out = props;
    return kSuccess;
}
static int SecureDTGetProperty(DTEntry entry, const char *name, const void **data, unsigned *size) {
    assert(entry==props);
    for (unsigned i=0;i<count;i++) if (!strcmp(props[i].name,name)) {
        *data=props[i].data;
        *size=props[i].size;
        return kSuccess;
    }
    return -1;
}
static const uint32_t test_cell[28] = {0x4c434854,0x1,0xc141accf,0x4,0x80900000,0x200000,0x8b900000,0x10000,0x8b910000,0xa000,0x8bc00000,0x13200000,0x4080000,0x10000,0xed18000,0x3e00000,0x3f40000,0x3e04000,0x16,0xf,0x5c0,0x5c2,0x1,0x1b3,0x1ac,0x280000,0x28e,0x1b0};
static const uint32_t test_modem[26] = {0x384d4854,0x1,0x1a,0xc141accf,0x4080000,0x10000,0x8bc00000,0x13200000,0x80900000,0x200000,0x2000000,0x400000,0x280000,0x1,0x0,0x2,0x1,0x3,0x7,0x0,0x2,0x0,0x2,0x4,0x108,0xed18000};
#define THOR_MODEM_METADATA_SIZE 0x10000u
#define THOR_MODEM_RMTFS_SIZE 0x280000u
#define THOR_MODEM_DMA_SIZE (THOR_MODEM_METADATA_SIZE + THOR_MODEM_RMTFS_SIZE)

SECURITY_READ_ONLY_LATE(static uint64_t) thor_modem_dma_tail;
void thor_modem_reserve_boot_dma(boot_args *);
bool thor_modem_get_boot_dma_ranges(uint64_t ranges[4]);

static bool
thor_modem_read_adt(DTEntry chosen, const char *name, void *result, size_t bytes, bool optional)
{
    const void *property = NULL;
    unsigned size = 0;
    if (SecureDTGetProperty(chosen, name, &property, &size) != kSuccess) {
        return optional;
    }
    if (property == NULL || size != bytes) {
        return false;
    }
    const volatile uint8_t *source = property;
    for (size_t i = 0; i < bytes; i++) {
        ((uint8_t *)result)[i] = source[i];
    }
    return true;
}

static bool
thor_modem_range_at_low32(const uint64_t range[2], uint64_t bytes)
{
    return range[0] && !(range[0] & PAGE_MASK) && range[1] == bytes &&
        range[0] <= 0x100000000ULL - bytes;
}

static bool
thor_modem_dma_overlap(uint64_t a, uint64_t a_size, uint64_t b, uint64_t b_size)
{
    return a < b + b_size && b < a + a_size;
}

static bool
thor_modem_prereqs_match(const uint32_t cell[28], const uint32_t modem[26])
{
    return modem[0] == 0x384d4854 && modem[1] == 1 && modem[2] == 26 &&
        modem[3] == cell[2] && modem[4] == cell[12] && modem[5] == cell[13] &&
        modem[6] == cell[10] && modem[7] == cell[11] &&
        modem[8] == cell[4] && modem[9] == cell[5] &&
        modem[10] == 0x2000000 && modem[11] == 0x400000 &&
        modem[12] == cell[25] && modem[13] == cell[22] &&
        modem[14] == 0 && modem[15] == 2 && modem[16] == 1 &&
        modem[17] == 3 && modem[18] == 7 && modem[19] == 0 &&
        modem[20] == 2 && modem[21] == 0 && modem[22] == 2 &&
        modem[23] == 4 && modem[24] == 264 && modem[25] == cell[14];
}

static void
thor_modem_check_carveouts(const uint32_t cell[28], unsigned *invalid, unsigned *overlap)
{
    for (unsigned row = 0; row < 4; row++) {
        const uint64_t start = cell[4 + 2 * row];
        const uint64_t length = cell[5 + 2 * row];
        const uint64_t end = start + length;
        if (!start || !length || ((start | length) & 0xfff) || end > 0x100000000ULL) {
            *invalid |= 1u << row;
            continue;
        }
        for (unsigned bank = 0; bank < pong_ram_range_count; bank++) {
            const struct pong_ram_range *range = &pong_ram_ranges[bank];
            if (start < range->end && end > range->start) {
                *overlap |= 1u << row;
                break;
            }
        }
        for (unsigned other = 0; other < row; other++) {
            if (thor_modem_dma_overlap(start, length,
                cell[4 + 2 * other], cell[5 + 2 * other])) {
                *invalid |= (1u << row) | (1u << other);
            }
        }
    }
}

/* Reserve from a loader-owned non-bootstrap bank before the aperture and
 * VM free lists are built. Both firmware slots must be absent/zero, since
 * partially populated or malformed firmware reservations need diagnosis.
 * The tail is excluded from VM and mapped later by the DMA consumer. */
void
thor_modem_reserve_boot_dma(boot_args *args)
{
    DTEntry chosen;
    uint32_t cell[28];
    uint32_t modem[26];
    unsigned invalid = 0, overlap = 0;
    uint64_t metadata[2] = { 0 };
    uint64_t rmtfs[2] = { 0 };
    uint64_t display[2] = { 0 };
    uint64_t audio[2] = { 0 };
    uint64_t usb[2] = { 0 };
    if (thor_modem_dma_tail || PAGE_SHIFT != 12 || pong_ram_range_count < 2 ||
        SecureDTLookupEntry(NULL, "/chosen", &chosen) != kSuccess ||
        !thor_modem_read_adt(chosen, "thor-cellular-profile", cell, sizeof(cell), false) ||
        !thor_modem_read_adt(chosen, "thor-modem-prereqs", modem, sizeof(modem), false) ||
        cell[0] != 0x4c434854 || cell[1] != 1 || cell[2] != 0xc141accf || cell[3] != 4 ||
        cell[4] != 0x80900000 || cell[5] != 0x200000 || cell[22] != 1 ||
        cell[23] != 435 || cell[24] != 428 || cell[25] != THOR_MODEM_RMTFS_SIZE ||
        !thor_modem_prereqs_match(cell, modem)) {
        return;
    }

    thor_modem_check_carveouts(cell, &invalid, &overlap);
    if (invalid || overlap ||
        !thor_modem_read_adt(chosen, "pong-modem-metadata", metadata, sizeof(metadata), true) ||
        !thor_modem_read_adt(chosen, "pong-rmtfs-dma", rmtfs, sizeof(rmtfs), true) ||
        metadata[0] || metadata[1] || rmtfs[0] || rmtfs[1] ||
        !thor_modem_read_adt(chosen, "thor-native-scanout", display, sizeof(display), false) ||
        !thor_modem_range_at_low32(display, 18ULL << 20) ||
        !thor_modem_read_adt(chosen, "pong-audio-dma", audio, sizeof(audio), true) ||
        !thor_modem_read_adt(chosen, "pong-usb-dma", usb, sizeof(usb), true) ||
        ((audio[0] || audio[1]) && !thor_modem_range_at_low32(audio, 0x10000)) ||
        ((usb[0] || usb[1]) && !thor_modem_range_at_low32(usb, 0x8000))) {
        return;
    }

    const uint64_t fb = args->Video.v_baseAddr;
    const uint64_t pitch = args->Video.v_rowBytes;
    const uint64_t height = args->Video.v_height;
    if (!fb || fb >= 0x100000000ULL || !pitch || !height ||
        height > (0x100000000ULL - fb) / pitch) {
        return;
    }

    unsigned selected = 0;
    uint64_t best = 0;
    for (unsigned i = 1; i < pong_ram_range_count; i++) {
        const struct pong_ram_range *bank = &pong_ram_ranges[i];
        if (bank->end > 0x100000000ULL || bank->end - bank->start <= THOR_MODEM_DMA_SIZE ||
            bank->end - bank->start <= best) {
            continue;
        }
        const uint64_t begin = bank->end - THOR_MODEM_DMA_SIZE;
        if (thor_modem_dma_overlap(begin, THOR_MODEM_DMA_SIZE, display[0], display[1]) ||
            /* The retained scanout validator checks that the next page is VM-owned. */
            (begin <= display[0] + display[1] && display[0] + display[1] < bank->end) ||
            thor_modem_dma_overlap(begin, THOR_MODEM_DMA_SIZE, fb, pitch * height) ||
            (audio[0] && thor_modem_dma_overlap(begin, THOR_MODEM_DMA_SIZE, audio[0], audio[1])) ||
            (usb[0] && thor_modem_dma_overlap(begin, THOR_MODEM_DMA_SIZE, usb[0], usb[1]))) {
            continue;
        }
        best = bank->end - bank->start;
        selected = i;
    }
    if (!selected) {
        return;
    }

    pong_ram_ranges[selected].end -= THOR_MODEM_DMA_SIZE;
    for (unsigned i = selected + 1; i < pong_ram_range_count; i++) {
        pong_ram_ranges[i].first_page -= THOR_MODEM_DMA_SIZE >> PAGE_SHIFT;
    }
    pong_ram_bytes -= THOR_MODEM_DMA_SIZE;
    thor_modem_dma_tail = pong_ram_ranges[selected].end;
}

bool
thor_modem_get_boot_dma_ranges(uint64_t ranges[4])
{
    if (!ranges || !thor_modem_dma_tail) {
        return false;
    }
    ranges[0] = thor_modem_dma_tail;
    ranges[1] = THOR_MODEM_METADATA_SIZE;
    ranges[2] = ranges[0] + THOR_MODEM_METADATA_SIZE;
    ranges[3] = THOR_MODEM_RMTFS_SIZE;
    return true;
}

static uint32_t cell[28], modem[26];
static uint8_t unaligned_cell[sizeof(cell)+1];
static uint64_t scratch[2], audio[2], usb[2], metadata[2], rmtfs[2];
static boot_args boot;
static const struct pong_ram_range banks[7] = {
    {0x800004000,0x810004000,0}, {0x800000000,0x800004000,0},
    {0x810004000,0x830000000,0}, {0xfdda4000,0xfefa4000,0},
    {0x840000000,0x900000000,0}, {0x900000000,0xa60000000,0},
    {0xa60200000,0xa80000000,0}
};
static void defaults(void) {
    thor_modem_dma_tail=0;
    count=0; pong_ram_bytes=0; pong_ram_range_count=7;
    memcpy(pong_ram_ranges,banks,sizeof(banks));
    for (unsigned i=0;i<7;i++) {
        pong_ram_ranges[i].first_page=pong_ram_bytes >> PAGE_SHIFT;
        pong_ram_bytes+=banks[i].end-banks[i].start;
    }
    memcpy(cell,test_cell,sizeof(cell)); memcpy(modem,test_modem,sizeof(modem));
    scratch[0]=0xfcba4000; scratch[1]=0x1200000;
    audio[0]=audio[1]=usb[0]=usb[1]=metadata[0]=metadata[1]=rmtfs[0]=rmtfs[1]=0;
    dt_add("thor-cellular-profile",cell,sizeof(cell));
    dt_add("thor-modem-prereqs",modem,sizeof(modem));
    dt_add("thor-native-scanout",scratch,sizeof(scratch));
    boot=(boot_args){{0xb8000000,5760,3200}};
}
static void check_pass(void) {
    uint64_t prior=pong_ram_bytes;
    uint64_t prior_index=pong_ram_ranges[4].first_page;
    uint64_t ranges[4];
    thor_modem_reserve_boot_dma(&boot);
    assert(thor_modem_get_boot_dma_ranges(ranges));
    assert(ranges[0]==0xfed14000 && ranges[1]==65536);
    assert(ranges[2]==0xfed24000 && ranges[3]==0x280000);
    assert(ranges[2]+ranges[3]==banks[3].end);
    assert(pong_ram_bytes==prior-THOR_MODEM_DMA_SIZE);
    assert(pong_ram_ranges[3].end==ranges[0] && pong_ram_ranges[3].start==banks[3].start);
    assert(pong_ram_ranges[4].first_page==prior_index-(THOR_MODEM_DMA_SIZE>>PAGE_SHIFT));
    uint64_t summed = 0;
    for (unsigned i=0;i<7;i++) {
        assert(pong_ram_ranges[i].first_page==(summed>>PAGE_SHIFT));
        summed+=pong_ram_ranges[i].end-pong_ram_ranges[i].start;
    }
    assert(summed==pong_ram_bytes);
    thor_modem_reserve_boot_dma(&boot);
    assert(summed==pong_ram_bytes);
    assert(!thor_modem_get_boot_dma_ranges(NULL));
}
static void check_skip(void) {
    uint64_t prior=pong_ram_bytes;
    uint64_t before=pong_ram_ranges[3].end;
    uint64_t ranges[4];
    thor_modem_reserve_boot_dma(&boot);
    assert(!thor_modem_get_boot_dma_ranges(ranges));
    assert(prior==pong_ram_bytes && before==pong_ram_ranges[3].end);
}
int main(void) {
    defaults();check_pass();
    defaults();memcpy(unaligned_cell+1,cell,sizeof(cell));props[0].data=unaligned_cell+1;check_pass();
    defaults();dt_add("pong-modem-metadata",metadata,sizeof(metadata));dt_add("pong-rmtfs-dma",rmtfs,sizeof(rmtfs));check_pass();
    defaults();cell[2]^=1;check_skip();
    defaults();modem[23]=0;check_skip();
    defaults();cell[4]=0xfed14000;modem[8]=cell[4];check_skip();
    defaults();props[1].size--;check_skip();
    defaults();metadata[0]=0x90000000;metadata[1]=0x10000;dt_add("pong-modem-metadata",metadata,sizeof(metadata));check_skip();
    defaults();rmtfs[0]=0x91000000;rmtfs[1]=0x280000;dt_add("pong-rmtfs-dma",rmtfs,sizeof(rmtfs));check_skip();
    defaults();dt_add("pong-modem-metadata",NULL,sizeof(metadata));check_skip();
    defaults();scratch[0]=0xfec00000;check_skip();
    defaults();scratch[0]=0xfdb14000;check_skip();
    defaults();scratch[0]+=1;check_skip();
    defaults();boot.Video.v_baseAddr=0xfed00000;check_skip();
    defaults();boot.Video.v_rowBytes=UINT64_MAX;check_skip();
    defaults();audio[0]=0xfed15000;audio[1]=0x10000;dt_add("pong-audio-dma",audio,sizeof(audio));check_skip();
    defaults();usb[0]=0xfed16000;usb[1]=0x8000;dt_add("pong-usb-dma",usb,sizeof(usb));check_skip();
    defaults();usb[0]=0x91000000;usb[1]=0x8001;dt_add("pong-usb-dma",usb,sizeof(usb));check_skip();
    defaults();pong_ram_ranges[3].end=0x100001000;check_skip();
    defaults();pong_ram_ranges[3].end=pong_ram_ranges[3].start+THOR_MODEM_DMA_SIZE;check_skip();
    defaults();pong_ram_range_count=1;check_skip();
    puts("21 low32 DMA carveout cases passed");
}
