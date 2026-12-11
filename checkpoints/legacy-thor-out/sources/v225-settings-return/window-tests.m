#define THOR_WINDOW_HOST 1
#import "candidate/window_cpu223.m"
#import <assert.h>
#import <dispatch/dispatch.h>
static uint64_t wall,cpu,reads;
uint64_t settings_trace_uptime223(void){return wall;}
static uint64_t cpu_clock(void){++reads;return cpu;}
static unsigned sends,action;
static UIWindow *win;
static UIEvent *event;
static struct window_cpu_receipt nested;
@implementation UITouch
-(CGPoint)locationInView:(UIWindow *)w{(void)w;return (CGPoint){0,0};}
@end
@implementation UIEvent @end
@implementation UIWindow
-(void)sendEvent:(UIEvent*)e{
 ++sends;
 switch(action){
 case 1: action=0;cpu+=5;wall+=8;match_window_cpu223(wall,&nested);break;
 case 2: action=0;[win sendEvent:e];break;
 case 3: action=0;@throw [NSException exceptionWithName:@"test" reason:nil userInfo:nil];
 }
 cpu+=10;wall+=15;
}
@end
static void stamp(UITouch *t){static unsigned ts;wall=1000000+10000*(++ts);cpu=10000+1100*ts;t.timestamp=(double)(wall-500)/1000000;}
static struct window_cpu_receipt get(void) {struct window_cpu_receipt r={0};match_window_cpu223(wall,&r);return r;}
int main(void){
 @autoreleasepool {
  win=[UIWindow new];event=[UIEvent new];UITouch *t=[UITouch new],*u=[UITouch new];t.phase=3;t.window=win;
  event.allTouches=[NSSet setWithObject:t];UIWindow *other=[UIWindow new];
  install_window_cpu223();install_window_cpu223();assert(previousWindow);
  stamp(t);[win sendEvent:event];cpu+=40;wall+=80;
  struct window_cpu_receipt r=get();assert(r.touch_us&&(int)r.cpu_us==50&&r.send_wall_us==15&&r.send_cpu_us==10&&!r.in_window);
  assert(!get().touch_us && sends==1);
  stamp(t);action=1;[win sendEvent:event];assert(sends==2 && nested.touch_us && nested.cpu_us==5 && nested.in_window && nested.send_wall_us==-1 && nested.send_cpu_us==-1);
  stamp(t);action=2;[win sendEvent:event];assert(sends==4&&!get().touch_us);
  stamp(t);[win sendEvent:event];[win sendEvent:event];assert(sends==6&&!get().touch_us);
  stamp(t);[other sendEvent:event];assert(sends==7&&!get().touch_us);
  event.allTouches=[NSSet setWithObjects:t,u,nil];stamp(t);[win sendEvent:event];assert(!get().touch_us);
  event.allTouches=[NSSet setWithObject:t];t.phase=2;stamp(t);[win sendEvent:event];assert(!get().touch_us);t.phase=3;
  stamp(t);[win sendEvent:event];wall+=500001;assert(!get().touch_us);
  stamp(t);action=3;@try{[win sendEvent:event];assert(0);}@catch(NSException *ex){(void)ex;}assert(depth==0&&!get().touch_us);
  stamp(t);cpu=UINT64_MAX;[win sendEvent:event];r=get();assert(r.touch_us&&r.cpu_us==-1&&r.send_cpu_us==-1);
  stamp(t);[win sendEvent:event];cpu=0;r=get();assert(r.cpu_us==-1);
  stamp(t);uint64_t before=reads;dispatch_group_t group=dispatch_group_create();
  dispatch_group_async(group,dispatch_get_global_queue(QOS_CLASS_DEFAULT,0),^{[win sendEvent:event];assert(!get().touch_us);});
  dispatch_group_wait(group,DISPATCH_TIME_FOREVER);assert(before==reads);
  while(accepted<32){stamp(t);[win sendEvent:event];assert(get().touch_us);}
  before=reads;stamp(t);[win sendEvent:event];assert(!get().touch_us&&reads==before);
  stop_window_cpu223();stamp(t);[win sendEvent:event];assert(!get().touch_us&&reads==before);
  puts("PASS prior exactly once per dispatch, returned/reentrant/exceptional window events, two windows/fingers, in-callback push, stale tap, two failed clocks, background filtering, one-shot and 32 event budget");
 }
}
