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

static BOOL deferRefresh(void) { return locked(1); }

@interface CacheBase : NSObject
@property NSUInteger fetches;
- (void)_fetchPlanItemsIfNeeded;
@end
@implementation CacheBase
- (void)_fetchPlanItemsIfNeeded { self.fetches++; }
@end
@interface CacheChild : CacheBase
@end
@implementation CacheChild
@end

@interface WrongCache : NSObject
- (BOOL)_fetchPlanItemsIfNeeded;
@end
@implementation WrongCache
- (BOOL)_fetchPlanItemsIfNeeded { return YES; }
@end

static void fetchOnWorker(CacheBase *cache) {
    dispatch_semaphore_t done = dispatch_semaphore_create(0);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        assert(![NSThread isMainThread]);
        [cache _fetchPlanItemsIfNeeded];
        dispatch_semaphore_signal(done);
    });
    assert(dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 5*NSEC_PER_SEC)) == 0);
}

static void checkPlanRefresh(void) {
    assert(!thorInstallPlanRefresh(Nil, deferRefresh));
    assert(!thorInstallPlanRefresh(NSObject.class, deferRefresh));
    assert(!thorInstallPlanRefresh(WrongCache.class, deferRefresh));
    assert(thorInstallPlanRefresh(CacheChild.class, deferRefresh));
    CacheBase *base = [CacheBase new];
    CacheChild *cache = [CacheChild new];
    uint8_t *a = slots + 2, *b = slots + 12;
    [base _fetchPlanItemsIfNeeded];
    assert(base.fetches == 1);
    dispatch_group_t queries = dispatch_group_create();
    for (unsigned i = 0; i < 4; i++)
        dispatch_group_async(queries, dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
            [cache _fetchPlanItemsIfNeeded];
        });
    [cache _fetchPlanItemsIfNeeded];
    assert(dispatch_group_wait(queries, dispatch_time(DISPATCH_TIME_NOW, 5*NSEC_PER_SEC)) == 0);
    assert(cache.fetches == 0); // PIN on the first SIM, concurrent page and prefetch requests.
    a[4]=3; a[7]=4; fetchOnWorker(cache);
    assert(cache.fetches == 0); // PUK.
    b[0]=1; b[2]=0; b[3]=2; b[4]=7; b[7]=2;
    [cache _fetchPlanItemsIfNeeded];
    assert(cache.fetches == 1); // A usable second SIM.
    b[0]=0; a[4]=7; a[7]=2;
    fetchOnWorker(cache); [cache _fetchPlanItemsIfNeeded];
    assert(cache.fetches == 3); // Unlock on the same object restores both paths.
    a[4]=2; a[7]=1; slots[0]=0;
    [cache _fetchPlanItemsIfNeeded]; assert(cache.fetches == 4);
    slots[0]=1; fetchOnWorker(cache); assert(cache.fetches == 4);
}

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
    checkPlanRefresh();
    puts("locked SIM plan and plan-cache refresh checks: passed");
} return 0; }
