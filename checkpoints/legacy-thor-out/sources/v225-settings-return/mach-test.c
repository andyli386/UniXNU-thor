#include "candidate/tap_pc225.h"
#include <assert.h>
#include <dispatch/dispatch.h>
#include <inttypes.h>
#include <mach/mach.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
static uint64_t touch, window, push;
static unsigned token, count;
static _Atomic(unsigned) out_count;
uint64_t settings_trace_uptime223(void)
{
    return clock_gettime_nsec_np(CLOCK_UPTIME_RAW)/1000;
}
static void output(char *line,int len)
{
    assert(len>0 && len<255);
    assert(strstr(line,"id=24 ui=") && strstr(line," pc=") && !strstr(line," pc=-"));
    printf("%s\n",line);
    atomic_fetch_add(&out_count,1);
}
__attribute__((noinline)) static uint64_t main_busy(uint64_t until)
{
    volatile uint64_t n=77;
    while(settings_trace_uptime223()<until) n=n*13007u+7;
    return n;
}
static void finish(void *ctx)
{
    (void)ctx;
    settings_pc225_report(token,24,touch,window,push);
}
int main(void)
{
    dispatch_queue_t q=dispatch_queue_create("thor.sampler.arm64.host",DISPATCH_QUEUE_SERIAL);
    thread_t main=mach_thread_self();assert(MACH_PORT_VALID(main));
    settings_pc225_init(main,q,output);
    window=settings_trace_uptime223();touch=window-500;
    settings_pc225_arm(touch,window);
    count=(unsigned)main_busy(window+285000);
    push=settings_trace_uptime223();token=settings_pc225_end();
    dispatch_sync_f(q,0,finish);
    assert(count && atomic_load(&out_count)==2);
    assert(mach_port_deallocate(mach_task_self(),main)==KERN_SUCCESS);
    puts("PASS real Mach main thread sampling, libSystem UUID/offset projection, on same-ISA hardware");
}
