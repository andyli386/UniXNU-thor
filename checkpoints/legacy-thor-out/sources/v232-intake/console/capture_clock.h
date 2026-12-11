#ifndef THOR_CAPTURE_CLOCK_H
#define THOR_CAPTURE_CLOCK_H
#include <mach/mach_time.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
static mach_timebase_info_data_t capture_timebase;
static void capture_init_timebase(void) {
    (void)mach_timebase_info(&capture_timebase);
}
/* Same raw counter as the kernel's absolutetime_to_nanoseconds and HID timestamps. */
static uint64_t capture_event_us(void) {
    static pthread_once_t once=PTHREAD_ONCE_INIT;
    pthread_once(&once,capture_init_timebase);
    if (!capture_timebase.denom) return 0;
    return (uint64_t)(((__uint128_t)mach_absolute_time()*capture_timebase.numer)/
                      ((uint64_t)capture_timebase.denom*1000));
}
static bool capture_fresh(uint64_t now,uint64_t event,uint64_t age) {
    if (!now || !event) return false;
    return event>now ? event-now<=1000000 : now-event<=age;
}
#endif
