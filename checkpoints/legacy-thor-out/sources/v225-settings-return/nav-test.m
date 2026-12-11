#import <UIKit/UIKit.h>
#include "candidate/navigation_completion185.h"
#include "candidate/return225.h"
#include <assert.h>
static unsigned confirmed,finished,legacy;
unsigned return225_interactive(unsigned t){++confirmed;return t?t:4;}
void return225_outcome(unsigned t,unsigned code){assert(t==2||t==4);finished=code;}
static void old(void *ctx,enum navigation_outcome out){assert(ctx==(void*)2);legacy=out;}
@implementation UIViewController @end
@interface Coord:NSObject<UIViewControllerTransitionCoordinator,UIViewControllerTransitionCoordinatorContext>
@property BOOL animated,interactive,cancelled,decline;
@property(nonatomic,strong) id target;
@end
@implementation Coord
-(BOOL)isAnimated{return self.animated;}
-(BOOL)isInteractive{return self.interactive;}
-(BOOL)isCancelled{return self.cancelled;}
-(id)viewControllerForKey:(NSString*)key{return [key isEqual:@"from"]?self.target:nil;}
-(BOOL)animateAlongsideTransition:(id)x completion:(void (^)(id<UIViewControllerTransitionCoordinatorContext>))block{(void)x;if(self.decline)return NO;block(self);return YES;}
@end
int main(void){@autoreleasepool{
    UIViewController *v=[UIViewController new];Coord *c=[Coord new];NSObject *target=[NSObject new];c.target=target;c.animated=YES;c.interactive=YES;v.transitionCoordinator=c;
    observe_navigation_completion(v,target,false,true,(void*)2,old,2);assert(confirmed==1&&finished==NAV_FINISHED&&legacy==NAV_FINISHED);
    c.cancelled=YES;observe_navigation_completion(v,target,false,true,NULL,NULL,0);assert(confirmed==2&&finished==NAV_CANCELLED);
    c.decline=YES;observe_navigation_completion(v,target,false,true,(void*)2,old,2);assert(legacy==NAV_DECLINED&&finished==NAV_DECLINED&&confirmed==3);
    c.decline=NO;c.interactive=NO;observe_navigation_completion(v,target,false,true,(void*)2,old,2);assert(confirmed==3&&legacy==NAV_CANCELLED);
    observe_navigation_completion(v,[NSObject new],false,true,(void*)2,old,2);assert(confirmed==3&&legacy==NAV_OTHER_TARGET&&finished==NAV_OTHER_TARGET);
    v.transitionCoordinator=nil;observe_navigation_completion(v,target,false,true,(void*)2,old,2);assert(confirmed==3&&legacy==NAV_NO_COORDINATOR&&finished==NAV_NO_COORDINATOR);
    puts("PASS actual production observer distinguishes interactive, cancelled, declined, other target and nil coordinator; legacy callback retained");
}}
