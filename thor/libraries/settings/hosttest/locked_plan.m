// SPDX-License-Identifier: BSD-2-Clause-Patent
#import "../base/locked_plan_queries.h"
#include <assert.h>

static uint8_t slots[22] = {1, 2};
static unsigned nativeCalls;
static BOOL locked(unsigned query) {
    assert(query == 1 || query == 2);
    return thorOnlyLockedCards([NSData dataWithBytes:slots length:sizeof slots]);
}
@interface PlanBase : NSObject
- (BOOL)feature;
- (id)wrong;
- (BOOL)wrong:(id)arg;
@end
@implementation PlanBase
- (BOOL)feature { ++nativeCalls; return YES; }
- (id)wrong { return self; }
- (BOOL)wrong:(__unused id)arg { return YES; }
@end
@interface PlanChild : PlanBase
@end
@implementation PlanChild
@end

int main(void) { @autoreleasepool {
    uint8_t *a = slots + 2, *b = slots + 12;
    a[0]=1; a[2]=0; a[3]=2; a[4]=2; a[7]=1; a[8]=3;
    b[0]=2; b[1]=3;
    assert(locked(1) && !thorOnlyLockedCards(nil));
    b[1]=6; assert(!locked(1));
    b[0]=1; b[3]=2; b[4]=7; b[7]=2; assert(!locked(1));
    b[4]=3; b[7]=4; assert(locked(2));
    b[2]=255; assert(!locked(1)); b[0]=0;
    a[4]=3; a[7]=1; assert(!locked(2)); a[7]=4; assert(locked(2));
    slots[0]=2; assert(!locked(1)); slots[0]=1;
    assert(!thorOnlyLockedCards([NSData dataWithBytes:slots length:21]));
    assert(!thorInstallPlanQuery(Nil,@selector(feature),1,locked));
    assert(!thorInstallPlanQuery(PlanChild.class,@selector(wrong),1,locked));
    assert(!thorInstallPlanQuery(PlanChild.class,@selector(wrong:),1,locked));
    assert(thorInstallPlanQuery(PlanChild.class,@selector(feature),1,locked));
    PlanBase *parent = [PlanBase new]; PlanChild *child = [PlanChild new];
    assert([parent feature] && ![child feature] && nativeCalls==1);
    a[4]=7; a[7]=2; assert([child feature] && nativeCalls==2);
    a[4]=2; a[7]=1;
    dispatch_semaphore_t done=dispatch_semaphore_create(0);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY,0), ^{
        assert([child feature]); dispatch_semaphore_signal(done);
    });
    assert(dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW,5*NSEC_PER_SEC))==0);
    assert(nativeCalls==3);
    assert(thorInstallPlanQuery(PlanBase.class,@selector(feature),2,locked));
    assert(![parent feature]);
    puts("locked SIM plan checks: passed");
} return 0; }
