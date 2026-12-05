#import "fixture.m"

// Stand in for the native service only. Use the production chooser and UIKit transitions.
static unsigned queries, prompts;
static BOOL omitSubscription;
@interface FixtureSubscription : NSObject <ThorSlotAddress> @end
@implementation FixtureSubscription
- (long long)slotID { return 1; }
- (NSUUID *)uuid { return [[[NSUUID alloc] initWithUUIDString:@"00000000-0000-4000-8000-000000000001"] autorelease]; }
@end
@interface FixturePhone : NSObject <ThorSubscriptionList> @end
@implementation FixturePhone
- (NSArray *)subscriptions { return omitSubscription ? @[] : @[[[[FixtureSubscription alloc] init] autorelease]]; }
- (void)getSubscriptionInfo:(void (^)(id<ThorSubscriptionList>, NSError *))reply {
    queries++;
    reply(self,nil);
}
- (void)promptForSIMUnlock:(id)context completion:(void (^)(NSError *))reply {
    if ([context isKindOfClass:FixtureSubscription.class]) prompts++;
    reply([NSError errorWithDomain:NSPOSIXErrorDomain code:5 userInfo:nil]);
}
@end

@interface CheckApp : UIResponder <UIApplicationDelegate> @end
@implementation CheckApp @end

static NSMutableArray *observations;
static void finish(NSString *reason) {
    [observations addObject:reason];
    NSString *path = [NSHomeDirectory() stringByAppendingPathComponent:@"Documents/result"];
    [[observations componentsJoinedByString:@"\n"] writeToFile:path atomically:YES
                                                      encoding:NSUTF8StringEncoding error:NULL];
}
static UIButton *entry(UIWindow *window) {
    UIButton *found = nil;
    UIViewController *root = window.rootViewController;
    for (UIView *v in root.view.subviews) {
        if (![v.accessibilityIdentifier isEqual:@"ThorSIMStatusEntry"]) continue;
        if (found || ![v isKindOfClass:UIButton.class]) return nil;
        found = (UIButton *)v;
    }
    if (!found || ![found.configuration.title isEqual:@"SIM 卡与 PIN"]) return nil;
    [window layoutIfNeeded];
    CGRect frame = [found convertRect:found.bounds toView:window];
    CGPoint center = CGPointMake(CGRectGetMidX(frame), CGRectGetMidY(frame));
    UIView *hit = [window hitTest:center withEvent:nil];
    if (![hit isDescendantOfView:found] || !CGRectContainsRect(window.bounds, frame) ||
        CGRectGetHeight(frame) < 44 || root.additionalSafeAreaInsets.bottom != 52) return nil;
    return found;
}
static void later(dispatch_block_t block) {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), block);
}
@interface CheckScene : UIResponder <UIWindowSceneDelegate>
@property(nonatomic, retain) UIWindow *window;
@end
@implementation CheckScene
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    self.window = [[[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene] autorelease];
    self.window.rootViewController = [[[UIViewController alloc] init] autorelease];
    [self.window makeKeyAndVisible];
}
- (void)sceneDidBecomeActive:(UIScene *)scene {
    static BOOL tested;
    if (tested) return;
    tested = YES;
    later(^{
        UIButton *button = entry(self.window);
        if (!button) { finish(@"FAIL first window"); return; }
        [observations addObject:@"no-nav / no snapshot / one visible touch target"];
        [button sendActionsForControlEvents:UIControlEventTouchUpInside];
        later(^{
            UIAlertController *sheet = (id)self.window.rootViewController.presentedViewController;
            if (![sheet isKindOfClass:UIAlertController.class] || ![sheet.message containsString:@"尚未收到"] ||
                sheet.actions.count != 1) { finish(@"FAIL missing snapshot"); return; }
            [sheet dismissViewControllerAnimated:NO completion:^{
                fixtureLocked = YES;
                UIWindow *replacement = [[[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene] autorelease];
                UIViewController *leaf = [[[UIViewController alloc] init] autorelease];
                UINavigationController *nav = [[[UINavigationController alloc] initWithRootViewController:leaf] autorelease];
                nav.navigationBarHidden = YES;
                replacement.rootViewController = nav;
                UIWindow *old = [[self.window retain] autorelease];
                self.window = replacement;
                [replacement makeKeyAndVisible];
                old.hidden = YES;
                later(^{
                    UIButton *second = entry(replacement);
                    if (!second) { finish(@"FAIL replacement window"); return; }
                    [observations addObject:@"new key window / hidden navigation bar / one visible touch target"];
                    [second sendActionsForControlEvents:UIControlEventTouchUpInside];
                    later(^{
                        UIAlertController *locked = (id)nav.presentedViewController;
                        if (![locked isKindOfClass:UIAlertController.class]) { finish(@"FAIL locked sheet"); return; }
                        NSArray *actions = [locked.actions valueForKey:@"title"];
                        if (![locked.message containsString:@"剩余 3 次"] ||
                            ![actions containsObject:@"卡槽 1 · 输入 SIM PIN"] ||
                            [actions containsObject:@"卡槽 2 · 输入 SIM PIN"]) { finish(@"FAIL slot actions"); return; }
                        [observations addObject:@"slot 1 PIN action / slot 2 no PIN action"];
                        ThorSIMStatus *status = [ThorSIMStatus shared];
                        [status requestPIN:1];
                        [status requestPIN:1]; // Duplicate tap while the chooser is still on screen.
                        later(^{
                            if (queries || prompts) { finish(@"FAIL requested before dismissal"); return; }
                            [locked dismissViewControllerAnimated:YES completion:nil];
                            later(^{
                                UIAlertController *failed = (id)nav.presentedViewController;
                                if (queries != 1 || prompts != 1 || ![failed isKindOfClass:UIAlertController.class] ||
                                    ![failed.message containsString:@"已找到此卡"]) { finish(@"FAIL prompt error display"); return; }
                                [observations addObject:@"one native request after dismissal / immediate service error visible"];
                                omitSubscription = YES;
                                [status requestPIN:1];
                                [failed dismissViewControllerAnimated:YES completion:nil];
                                later(^{
                                    UIAlertController *absent = (id)nav.presentedViewController;
                                    if (queries != 2 || prompts != 1 || ![absent isKindOfClass:UIAlertController.class] ||
                                        ![absent.message containsString:@"还未提供"]) { finish(@"FAIL missing subscription"); return; }
                                    [observations addObject:@"missing subscription visible / zero additional native prompts"];
                                    finish(@"PASS");
                                });
                            });
                        });
                    });
                });
            }];
        });
    });
}
@end

int main(int argc, char **argv) {
    @autoreleasepool {
        observations = [NSMutableArray new];
        thorInstallSIMStatus();
        return UIApplicationMain(argc, argv, nil, @"CheckApp");
    }
}
