#include <assert.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define PONG_TOUCH_DOWN 1
#define PONG_TOUCH_MOVE 2
#define PONG_TOUCH_UP 3
static unsigned max_x = 14400, max_y = 32000;
static bool thor_salixp = true;
static uint64_t clock_us;
static unsigned reports, releases, downs, printed;
static uint8_t fifo[32][8];
static unsigned pending;
static uint32_t released_id, last_x, last_y;
static void touch_post(uint32_t type, uint32_t id, uint32_t x, uint32_t y) {
    ++reports;
    downs += type == PONG_TOUCH_DOWN;
    if (type == PONG_TOUCH_UP) {++releases;released_id = id;last_x = x; last_y = y;}
}
static bool allow_scan = true, allow_reset = true, high = true, idok = true;
static unsigned scans, resets, idreads;
static uint16_t readid = 0x3640;
#define SALIXP_CHIP_ID 0x3640
#define PIN_INT 156
static bool gpio_get(int pin) {assert(pin == PIN_INT);return high;}
static bool salixp_identify(uint16_t *out) {++idreads;if(idok)*out=readid;return idok;}
static bool fts_scan_on(void) {++scans;return allow_scan;}
static bool fts_system_reset(void) {++resets;return allow_reset;}
static bool fts_read_event(uint8_t *p) {
    memset(p,0,8); if (!pending) return true;
    memcpy(p,fifo[0],8); --pending; p[7] = pending;
    memmove(fifo, fifo+1, pending*8); return true;
}
static bool fts_read(unsigned opcode, unsigned addr0, unsigned addr1, void *p, unsigned len) {
    (void)opcode;(void)addr0;(void)addr1; assert(len == pending*8);
    memcpy(p,fifo,len); pending=0;return true;
}
static unsigned long long fts_monotonic_us(void) {return clock_us;}
static int test_log(const char *format, ...) {
    if (strstr(format,"CONTACT V184")) {
        assert(releases != 0); ++printed;
        va_list ap;va_start(ap,format);vprintf(format,ap);va_end(ap);
    }
    return 0;
}
#define printf test_log
#include "fts-test-source.inc"
#undef printf

static void add(uint8_t header,uint8_t slot,uint8_t kind,uint16_t x,uint16_t y) {
    assert(pending<32);
    uint8_t *p=fifo[pending++];memset(p,0,8);
    p[0]=header;p[1]=(slot<<4)|kind;p[2]=x;p[3]=x>>8;p[4]=y;p[5]=y>>8;
}
static struct salixp_poll_timing pump(uint64_t at) {
    clock_us=at;struct salixp_poll_timing timing={0};++seen.polls;assert(salixp_poll(&timing));
    assert(pending==0);return timing;
}
int main(void) {
    /* Hover-only reports never appear as contact, even after a LEAVE. */
    add(0x12,0,5,27,55);add(0x2f,0,5,30,57);add(0x3c,0,5,1,1);pump(1000);
    assert(reports==0 && !fts_has_contact());
    /* Real contact -> hover emits exactly one UP at the last touch point. */
    add(0x1e,0,1,100,200);pump(2000);
    assert(downs==1 && contact[0].down);uint32_t x=contact[0].x, y=contact[0].y;
    add(0x24,0,5,9000,20000);add(0x25,0,5,9200,21000);add(0x30,0,5,0,0);pump(3000);
    assert(releases==1 && !contact[0].down && x==last_x && y==last_y && printed==1);
    /* Resume from hover with a contact motion when hardware omits ENTER. */
    add(0x2e,0,2,300,500);pump(4000);assert(downs==2 && contact[0].down);
    /* The normal held contact survives two seconds of empty successful polls. */
    for(unsigned i=1;i<=100;i++){assert(pump(4000+i*20000).empty);assert(contact[0].down);}
    assert(releases==1 && salixp_empty_reads==100);
    add(0x31,0,2,0,0);pump(2024000);
    assert(releases==2 && printed==2 && salixp_trace[0].max_gap_us==2020000 && !contact[0].down);
    /* Independent contacts and down/hover/up in a single FIFO batch. */
    add(0x1d,1,1,700,700);add(0x1d,2,1,900,900);add(0x26,2,5,0,0);add(0x32,2,5,0,0);
    struct salixp_poll_timing t=pump(2030000);
    assert(releases==3 && released_id==2 && t.paired_mask==(1U<<2));
    assert(contact[1].down && !contact[2].down);
    /* Invalid slot and unhandled classification leave the active slot intact. */
    add(0x22,15,5,1,1);add(0x26,1,0,1,1);pump(2040000);assert(releases==3 && contact[1].down);
    add(0x3b,1,1,0,0);pump(2050000);assert(releases==4 && !fts_has_contact());
    /* Same-slot rows for another contact and an ordinary stationary short tap. */
    add(0x10,1,1,900,900);add(0x33,1,1,0,0);t=pump(2060000);assert(t.paired_mask==(1U<<1));assert(releases==5);
    /* The older FST2 classifier still waits for LEAVE. */
    thor_salixp=false;uint8_t e[]={0x13,1,10,0,20,0,0,0};
    assert(fts_dispatch(e,NULL));e[0]=0x23;e[1]=5;assert(fts_dispatch(e,NULL));assert(contact[0].down);
    e[0]=0x33;assert(fts_dispatch(e,NULL));assert(!contact[0].down && releases==6);
    uint16_t chip = 0;
    thor_salixp = true;
    assert(!strcmp("match",run_probe(&chip)) && chip==0x3640 && idreads==1);
    high=false;assert(!strcmp("busy",run_probe(&chip)) && !chip && idreads==1);high=true;
    readid=0;assert(!strcmp("mismatch",run_probe(&chip)) && !chip && idreads==2);
    idok=false;assert(!strcmp("io-error",run_probe(&chip)) && !chip && idreads==3);idok=true;
    /* Semantically valid stalls on the bus and an idle screen must never synthesize input or reset. */
    unsigned before_reports=reports;
    for(unsigned i=0;i<1000;i++) {assert(pump(3000000+i*40000).empty); assert(!strcmp("mismatch",run_probe(&chip)));}
    assert(reports==before_reports && resets==0 && scans==0);
    uint8_t status[]={0x43,1,0xa0,0,1,0,0,0};memcpy(fifo[pending++],status,8);pump(44000000);
    assert(salixp_scan_echo_us==44000000 && salixp_status==1);
    status[4]=0;memcpy(fifo[pending++],status,8);pump(44001000);
    assert(salixp_status_us==44001000 && salixp_scan_echo_us==44000000);
    /* FST2 fault values never reset SALIXP, unrelated errors do not spend its budget. */
    add(0xf3,0,1,0,0);add(0xf3,0,5,0,0);add(0xf3,2,3,0,0);pump(44002000);
    assert(!resets && !scans && !salixp_fault_attempts);
    add(0x13,3,1,100,200);pump(44003000);assert(fts_has_contact());
    unsigned ids = idreads;assert(!strcmp("busy",run_probe(&chip)) && ids==idreads);
    unsigned before_ups=releases, before_downs=downs, counted_ups=seen.releases;
    add(0xf3,0,6,0,0);add(0x23,3,1,100,200);t=pump(44004000);
    assert(t.discard_batch && !fts_has_contact() && releases==before_ups+1 && downs==before_downs);
    assert(seen.releases==counted_ups+1 && resets==1 && scans==1 && !salixp_scan_echo_us);
    /* One genuine post-reset contact re-arms recovery; old burst rows cannot do so. */
    add(0x13,2,1,300,400);pump(44005000);assert(!salixp_fault_attempts);
    allow_reset=false;add(0xf3,15,0,0,0);pump(44006000);
    assert(!fts_has_contact() && resets==4 && scans==1 && salixp_fault_limit_reported);
    allow_reset=true;add(0xf3,0,6,0,0);pump(44007000);assert(resets==4 && scans==1);
    add(0x13,0,1,400,500);pump(44008000);assert(!salixp_fault_limit_reported);
    allow_scan=false;add(0xf3,15,0,0,0);pump(44009000);
    assert(resets==7 && scans==4 && !fts_has_contact());
    allow_scan=true;thor_salixp=false;uint8_t error[]={0xf3,6,0,0,0,0,0,0};
    assert(fts_dispatch(error,NULL) && resets==7);error[1]=1;
    assert(fts_dispatch(error,NULL) && resets==8 && scans==5);
    /* Already-read READY suffix may contain a genuine but older scan echo and contact. */
    thor_salixp=true;status[4]=1;
    memcpy(fifo[pending++],status,8);pump(45000000);assert(salixp_scan_echo_us==45000000);
    const unsigned before_ready_downs=downs;
    add(FTS_EVENT_READY,0,0,0,0);memcpy(fifo[pending++],status,8);
    add(0x13,0,1,400,500);t=pump(45001000);
    assert(t.scan_sent_during_batch && !t.discard_batch && scans==6);
    assert(salixp_scan_echo_us==0 && fts_has_contact() && downs==before_ready_downs+1);
    memcpy(fifo[pending++],status,8);add(0x33,0,1,0,0);t=pump(45002000);
    assert(!t.scan_sent_during_batch && salixp_scan_echo_us==45002000 && !fts_has_contact());
    /* An echo before READY from the same burst cannot survive the new request either. */
    memcpy(fifo[pending++],status,8);add(FTS_EVENT_READY,0,0,0,0);pump(45003000);
    assert(!salixp_scan_echo_us && scans==7);
    puts("PASS: new scan after READY excludes pre-read echo in both orders, preserves touch and accepts a new FIFO echo");
    puts("PASS: actual v186 SALIXP parser, hover, hold, mixed slots, exact scan echo, GPIO probes (match/mismatch/io/busy), 1000 idle reads, watchdog/ESD recovery, stale suffix, failed reset/scan, bounded retries and FST2 compatibility");
    return 0;
}
