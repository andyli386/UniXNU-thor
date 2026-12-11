#define THOR_WINDOW_HOST 1
#import "candidate/window_cpu223.m"
#include <assert.h>
#include <stdio.h>
static uint64_t wall=2000000,cpu=1000000;
uint64_t settings_trace_uptime223(void){return ++wall;}
static uint64_t cpu_clock(void){return ++cpu;}
static unsigned app_n,window_n,navigation_n,oldsend_n,oldpush_n,newpush_n;
static struct window_cpu_receipt matched;
static uint64_t legacy_stamp,legacy_push;
@interface App:NSObject
-(void)sendEvent:(UIEvent*)event;
@end
@interface Navigation:NSObject
-(void)pushViewController:(id)c animated:(BOOL)a;
@end
static UIWindow *w;
static Navigation *nav;
@implementation UITouch
-(CGPoint)locationInView:(UIWindow *)w{(void)w;return (CGPoint){0,0};}
@end
@implementation UIEvent @end
@implementation App
-(void)sendEvent:(UIEvent*)event {++app_n;[w sendEvent:event];}
@end
@implementation UIWindow
-(void)sendEvent:(UIEvent*)event { (void)event;++window_n;[nav pushViewController:nil animated:YES];}
@end
@implementation Navigation
-(void)pushViewController:(id)c animated:(BOOL)a{(void)c;(void)a;++navigation_n;}
@end
typedef void (*Send)(id,SEL,id);typedef void (*Push)(id,SEL,id,BOOL);
static Send savedApp;static Push savedOld,savedNew;
static void oldsend(id app,SEL s,UIEvent*e){++oldsend_n;legacy_stamp=(uint64_t)([(UITouch*)e.allTouches.anyObject timestamp]*1e6);savedApp(app,s,e);}
static void oldpush(id obj,SEL s,id c,BOOL a){++oldpush_n;legacy_push=settings_trace_uptime223();savedOld(obj,s,c,a);}
static void v185push(id obj,SEL s,id c,BOOL a){++newpush_n;match_window_cpu223(settings_trace_uptime223(),&matched);savedNew(obj,s,c,a);}
static void legacy(void){
    savedApp=(Send)method_setImplementation(class_getInstanceMethod(App.class,@selector(sendEvent:)),(IMP)oldsend);
    savedOld=(Push)method_setImplementation(class_getInstanceMethod(Navigation.class,@selector(pushViewController:animated:)),(IMP)oldpush);
}
static void current(void){
    assert(install_window_cpu223());
    Method m=class_getInstanceMethod(Navigation.class,@selector(pushViewController:animated:));
    savedNew=(Push)method_getImplementation(m);method_setImplementation(m,(IMP)v185push);
}
int main(int argc,char**argv){(void)argv;@autoreleasepool{
    if(argc>1){legacy();current();}else{current();legacy();}
    App *app=[App new];nav=[Navigation new];w=[UIWindow new];
    UITouch *t=[UITouch new];t.phase=UITouchPhaseEnded;t.window=w;t.timestamp=1.90;
    UIEvent *e=[UIEvent new];e.allTouches=[NSSet setWithObject:t];[app sendEvent:e];
    assert(legacy_push && matched.touch_us==legacy_stamp && matched.in_window && matched.cpu_us==1);
    assert(app_n==1&&window_n==1&&navigation_n==1&&oldsend_n==1&&oldpush_n==1&&newpush_n==1);
    assert(matched.send_wall_us==-1&&matched.send_cpu_us==-1);
    puts(argc>1?"PASS prior UIKit app/navigation observers installed before v185":"PASS prior UIKit app/navigation observers installed after v185");}}
