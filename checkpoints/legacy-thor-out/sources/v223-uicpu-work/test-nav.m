#import <Foundation/Foundation.h>
#include <assert.h>
#include <dispatch/dispatch.h>
#include <limits.h>
#include <mach/mach_time.h>
#include <objc/message.h>
#include <pthread.h>
#include <sys/sysctl.h>
#include <time.h>

static uint64_t clock_wall_us, clock_cpu_us;
static bool clock_failed;
static unsigned cpu_reads, native_events, native_pushes, written;
static char output[100][240];

static uint64_t mock_absolute(void) { return clock_wall_us * 1000; }
static int mock_cpu(clockid_t which, struct timespec *v) {
    assert(which == CLOCK_THREAD_CPUTIME_ID);
    ++cpu_reads;
    if (clock_failed) return -1;
    v->tv_sec=clock_cpu_us / 1000000;
    v->tv_nsec=(clock_cpu_us % 1000000) * 1000;
    return 0;
}
static int mock_log(const char *name, void *old, size_t *oldlen,
                    void *data, size_t size) {
    assert(!strcmp(name, "kern.pong_diagnostic") && !old && !oldlen);
    assert(written < 100 && size < sizeof(output[0]));
    memcpy(output[written], data, size);
    output[written++][size]=0;
    return 0;
}
#define mach_absolute_time mock_absolute
#define clock_gettime mock_cpu
#define sysctlbyname mock_log
#include "settings-navigation-timing.c"
#undef mach_absolute_time
#undef clock_gettime
#undef sysctlbyname

@interface MockTouch : NSObject
@property(nonatomic) long phase;
- (double)timestamp;
@end
@implementation MockTouch
- (double)timestamp { return (double)(clock_wall_us-123)/1e6; }
@end
@interface MockEvent : NSObject
@property(nonatomic, strong) NSSet *allTouches;
@property(nonatomic) long type;
@end
@implementation MockEvent
@end

static int strategy;
static MockEvent *ended_event;
static void pushed(id obj,SEL s,id target,BOOL a) { ++native_pushes; }
static void stamp(uint64_t wall,uint64_t cpu) { clock_wall_us=wall;clock_cpu_us=cpu; }
static void dispatched(id self,SEL sel,id event) {
    ++native_events;
    clock_wall_us+=1000;clock_cpu_us+=600;
    if (strategy==1) {
        observe_push(nil,NULL,nil,YES);
    } else if (strategy==2) {
        strategy=0;
        observe_send_event(nil,NULL,ended_event);
    }
}
static void drain(void) { dispatch_sync(receipt_queue, ^{}); }
static void check_last(const char *suffix) {
    drain();
    assert(written>=2 && strstr(output[written-2],"Pong Settings: nav touch="));
    assert(strstr(output[written-1],"Pong Settings: navcpu223 touch="));
    assert(strstr(output[written-1],suffix));
}
int main(void) {
    @autoreleasepool {
        timebase.numer=1; timebase.denom=1;
        receipt_queue=dispatch_queue_create("navcpu223", DISPATCH_QUEUE_SERIAL);
        type_sel=@selector(type); touches_sel=@selector(allTouches);
        count_sel=@selector(count); any_sel=@selector(anyObject);
        phase_sel=@selector(phase); timestamp_sel=@selector(timestamp);
        native_push=pushed;native_send_event=dispatched;
        MockTouch *touch=[MockTouch new];touch.phase=3;
        ended_event=[MockEvent new];ended_event.allTouches=[NSSet setWithObject:touch];
        stamp(1000000,100000);observe_send_event(nil,NULL,ended_event);
        stamp(1100000,135000);observe_push(nil,NULL,nil,YES);
        check_last("main_cpu_us=35000 send_wall_us=1000 send_cpu_us=600");
        unsigned before=cpu_reads;
        observe_push(nil,NULL,nil,YES);drain();assert(written==2 && cpu_reads==before);
        strategy=1;stamp(2000000,200000);observe_send_event(nil,NULL,ended_event);
        check_last("main_cpu_us=600 send_wall_us=-1 send_cpu_us=-1");
        strategy=2;stamp(3000000,300000);observe_send_event(nil,NULL,ended_event);
        stamp(3010000,306000);observe_push(nil,NULL,nil,YES);
        check_last("main_cpu_us=5400 send_wall_us=1000 send_cpu_us=600");
        clock_failed=true;stamp(4000000,400000);observe_send_event(nil,NULL,ended_event);
        clock_failed=false;stamp(4010000,410000);observe_push(nil,NULL,nil,YES);
        check_last("main_cpu_us=-1 send_wall_us=1000 send_cpu_us=-1");
        stamp(5000000,550000);observe_send_event(nil,NULL,ended_event);
        stamp(5007000,540000);observe_push(nil,NULL,nil,YES);
        check_last("main_cpu_us=-1 send_wall_us=1000 send_cpu_us=600");
        stamp(6000000,600000);observe_send_event(nil,NULL,ended_event);
        before=cpu_reads;stamp(6600000,660000);observe_push(nil,NULL,nil,YES);
        drain();assert(cpu_reads==before && written==10);
        touch.phase=2;observe_send_event(nil,NULL,ended_event);assert(cpu_reads==before);
        touch.phase=3;ended_event.type=1;observe_send_event(nil,NULL,ended_event);
        assert(cpu_reads==before);ended_event.type=0;
        receipt_count=ReceiptLimit;
        observe_send_event(nil,NULL,ended_event);observe_push(nil,NULL,nil,YES);
        assert(cpu_reads==before && written==10);
        assert(native_events==10 && native_pushes==8);
        puts("PASS actual navigation hooks: wall/CPU, after/in/nested send, invalid/regressing clock, duplicate/expired/non-touch/capped, native forwarding");
    }
}
