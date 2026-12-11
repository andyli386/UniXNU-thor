#define THOR_WINDOW_HOST 1
#import "candidate/window_cpu223.m"
#include <assert.h>
#include <time.h>
static CGPoint pt;
static unsigned fw,fail;
static uint64_t wall=2000000;
uint64_t settings_trace_uptime223(void){return wall+=20;}
static uint64_t cpu_clock(void){return 10;}
@implementation UITouch
-(CGPoint)locationInView:(UIWindow*)w{(void)w;return pt;}
@end
@implementation UIEvent @end
@implementation UIWindow
-(void)sendEvent:(UIEvent*)e{(void)e;++fw;if(fail)@throw [NSException exceptionWithName:@"X" reason:nil userInfo:nil];}
@end
static UIEvent *ev;static UITouch *t;static UIWindow *w;
static unsigned seq;
static void feed(unsigned phase,double x,double y){pt=(CGPoint){x,y};t.phase=phase;t.timestamp=(double)(wall-50)/1e6;[w sendEvent:ev];++seq;assert(fw==seq);}
int main(void){@autoreleasepool{
    return225_init(mach_thread_self());assert(install_window_cpu223());
    w=[UIWindow new];w.bounds=(CGRect){.size={390,844}};t=[UITouch new];t.window=w;ev=[UIEvent new];ev.allTouches=[NSSet setWithObject:t];
    feed(0,2,500);assert(!observed_token);return225_enable();
    feed(0,60,500);assert(!observed_token);feed(0,4,500);assert(observed_token==1);
    feed(1,7,540);assert(!dragged);
    feed(1,44,502);assert(dragged && observed_token==1);
    feed(3,150,505);assert(!observed_token);
    assert(return225_pop_enter()==1);assert(!return225_pop_enter());
    feed(0,5,450);assert(observed_token==2);
    UITouch *second=[UITouch new];ev.allTouches=[NSSet setWithObjects:t,second,nil];
    feed(1,50,451);assert(!observed_token && !return225_pop_enter());
    ev.allTouches=[NSSet setWithObject:t];feed(0,4,400);assert(observed_token==3);
    fail=1;@try{feed(1,52,402);assert(false);}@catch(NSException *e){(void)e;}
    assert(fw==seq+1 && !observed_token && !return225_pop_enter());
    ++seq;fail=0;feed(0,5,501);assert(observed_token==4);feed(3,90,502);
    assert(!observed_token && !return225_room());
    feed(0,130,300);assert(!return225_pop_enter());
    puts("PASS actual UIWindow forwarding for edge/nonedge, horizontal vs vertical, up before native pop, multi-touch, exception retires association");
}}
