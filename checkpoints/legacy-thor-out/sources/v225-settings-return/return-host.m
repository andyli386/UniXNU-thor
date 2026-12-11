#import <Foundation/Foundation.h>
#include <assert.h>
#include <time.h>
#include "candidate/return225.c"
uint64_t settings_trace_uptime223(void){return clock_gettime_nsec_np(CLOCK_UPTIME_RAW)/1000;}
int main(void){@autoreleasepool{
    thread_t main=mach_thread_self();return225_init(main);
    uint64_t w=now();assert(!return225_edge(w-200,w));return225_enable();
    unsigned t=return225_edge(w-200,w);assert(t==1);
    return225_delivery(t,ReturnDown,true,false);return225_delivery(t,ReturnDown,false,true);
    assert(return225_pop_enter()==t);return225_pop_return(t);assert(return225_interactive(t)==t);
    return225_outcome(t,7);return225_delivery(t,ReturnEnd,true,false);return225_delivery(t,ReturnEnd,false,true);
    /* Keep this exact main thread busy. Timer, Mach capture and disk queues remain independent. */
    while(now()<w+2150000) { __asm__ volatile("":::"memory"); }
    NSDate *end=[NSDate dateWithTimeIntervalSinceNow:3.35];
    while([end timeIntervalSinceNow]>0) [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.025]];
    dispatch_sync(writer,^{});
    assert(total_samples==2 && attempts[0].samples==2);
    for(unsigned i=0;i<4;i++) assert(atomic_load(&attempts[0].checks[i].ack)>=attempts[0].checks[i].posted && attempts[0].checks[i].posted);
    assert(flushes>0 && store_fd>=0);
    assert(return225_interactive(0)==2);return225_outcome(2,6);
    unsigned q=return225_edge(now()-20,now());assert(q==3);return225_invalidate_edge();assert(!return225_pop_enter());
    q=return225_edge(now()-20,now());assert(q==4);return225_delivery(q,ReturnDrag,true,false);return225_delivery(q,ReturnDrag,false,false);
    assert(!return225_room() && !return225_edge(now()-8,now()));
    dispatch_sync(writer,^{});dispatch_sync(writer,^{flush(NULL);});
    assert(mach_port_deallocate(mach_task_self(),main)==KERN_SUCCESS);
    printf("PASS exact four deadlines, first two stalled and symbolized, later acks, native-only/cancel/throw, no main-thread file I/O, durable flush groups=%llu\n",(unsigned long long)flushes);
}}
