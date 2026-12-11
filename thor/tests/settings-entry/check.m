#import "fixture.m"

// Stand in for the native service only. Use the production chooser and UIKit transitions.
static _Atomic(unsigned) queries, prompts, clients, interruptions;
static _Atomic(bool) omitSubscription, acceptPrompt, reusedClient, mainThreadQuery, removeOnInterrupt;
@interface FixtureSubscription : NSObject <ThorSlotAddress> @end
@implementation FixtureSubscription
- (long long)slotID { return 1; }
- (NSUUID *)uuid { return [[[NSUUID alloc] initWithUUIDString:@"00000000-0000-4000-8000-000000000001"] autorelease]; }
@end
@interface FixturePhone : NSObject <ThorSubscriptionList> { BOOL _queried; } @end
@implementation FixturePhone
- (id)init { self = [super init]; if (self) ++clients; return self; }
- (NSArray *)subscriptions { return omitSubscription ? @[] : @[[[[FixtureSubscription alloc] init] autorelease]]; }
- (void)getSubscriptionInfo:(void (^)(id<ThorSubscriptionList>, NSError *))reply {
    ++queries;
    if (_queried) reusedClient = true;
    if ([NSThread isMainThread]) mainThreadQuery = true;
    _queried = YES;
    if (interruptions) {
        --interruptions;
        if (removeOnInterrupt) dispatch_async(dispatch_get_main_queue(), ^{ fixtureLocked = NO; });
        reply(nil, [NSError errorWithDomain:NSCocoaErrorDomain code:NSXPCConnectionInterrupted userInfo:nil]);
    }
    else reply(self,nil);
}
- (void)promptForSIMUnlock:(id)context completion:(void (^)(NSError *))reply {
    if ([context isKindOfClass:FixtureSubscription.class]) prompts++;
    reply(acceptPrompt ? nil : [NSError errorWithDomain:NSPOSIXErrorDomain code:5 userInfo:nil]);
}
@end

@interface CheckApp : UIResponder <UIApplicationDelegate> @end
@implementation CheckApp @end

static NSMutableArray *observations;
static void finish(NSString *reason) {
    if ([reason hasPrefix:@"FAIL"]) {
        [observations addObject:[NSString stringWithFormat:@"queries=%u clients=%u prompts=%u interrupts-left=%u card=%d reused=%d on-main=%d",
                                 (unsigned)queries,(unsigned)clients,(unsigned)prompts,(unsigned)interruptions,
                                 fixtureLocked,(int)reusedClient,(int)mainThreadQuery]];
    }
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
static void waitForSheet(BOOL (^ready)(void), unsigned remaining, dispatch_block_t done, NSString *failure) {
    if (ready()) { done(); return; }
    if (!remaining) { finish(failure); return; }
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 100 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
        waitForSheet(ready, remaining - 1, done, failure);
    });
}
static UIAlertAction *slotOneAction(UIAlertController *sheet) {
    for (UIAlertAction *action in sheet.actions)
        if ([action.title isEqual:@"卡槽 1 · 输入 SIM PIN"]) return action;
    return nil;
}
static void testLiveSheet(UIAlertController *sheet, dispatch_block_t done) {
    fixtureLocked = YES;
    waitForSheet(^BOOL{
        return [sheet.message containsString:@"剩余 3 次"] && slotOneAction(sheet).enabled;
    }, 50, ^{
        fixtureLocked = NO;
        waitForSheet(^BOOL{
            return [sheet.message containsString:@"尚未收到"] && !slotOneAction(sheet).enabled;
        }, 50, ^{
            [observations addObject:@"open sheet follows absent -> PIN required -> removed; stale PIN action disabled"];
            done();
        }, @"FAIL stale live PIN action");
    }, @"FAIL live PIN state");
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
            testLiveSheet(sheet, ^{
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
                                    interruptions = 2;
                                    [status requestPIN:1];
                                    [absent dismissViewControllerAnimated:YES completion:nil];
                                    waitForSheet(^BOOL{
                                        UIAlertController *sheet = (id)nav.presentedViewController;
                                        return [sheet isKindOfClass:UIAlertController.class] && !sheet.isBeingPresented &&
                                               [sheet.message containsString:@"电话服务连接中断"];
                                    }, 55, ^{
                                        UIAlertController *down = (id)nav.presentedViewController;
                                        if (queries != 4 || prompts != 1 || ![down.message containsString:@"电话服务连接中断"]) {
                                            finish(@"FAIL interrupted subscription query"); return;
                                        }
                                        [observations addObject:@"interrupted subscription / explicit notice / zero additional native prompts"];
                                        omitSubscription = NO;
                                        removeOnInterrupt = true;
                                        interruptions = 1;
                                        [status requestPIN:1];
                                        [down dismissViewControllerAnimated:YES completion:nil];
                                        waitForSheet(^BOOL{
                                            UIAlertController *sheet = (id)nav.presentedViewController;
                                            return [sheet isKindOfClass:UIAlertController.class] && !sheet.isBeingPresented &&
                                                   [sheet.message containsString:@"卡状态已变化"];
                                        }, 55, ^{
                                            UIAlertController *changed = (id)nav.presentedViewController;
                                            if (queries != 5 || prompts != 1 || ![changed.message containsString:@"卡状态已变化"]) {
                                                finish(@"FAIL removed card retried"); return;
                                            }
                                            [observations addObject:@"card removed between attempts cancels retry"];
                                            fixtureLocked = YES;
                                            removeOnInterrupt = false;
                                            interruptions = 1;
                                            acceptPrompt = true;
                                            [status requestPIN:1];
                                            [changed dismissViewControllerAnimated:YES completion:nil];
                                            dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 9 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
                                                if (queries != 7 || clients != 7 || prompts != 2 || reusedClient ||
                                                    mainThreadQuery || nav.presentedViewController) {
                                                    finish(@"FAIL reconnect / native acknowledgement / timeout"); return;
                                                }
                                                [observations addObject:@"fresh connections / off-main subscription reads / one native request after recovery / no timeout alert after acknowledgement"];
                                                fixtureNoRadio = true;
                                                interruptions = 1;
                                                const uint8_t searching[] = {1,2,2,2};
                                                fixtureNetwork = [[NSData alloc] initWithBytes:searching length:sizeof searching];
                                                [status requestPIN:1];
                                                waitForSheet(^BOOL{
                                                    UIAlertController *sheet = (id)nav.presentedViewController;
                                                    return [sheet isKindOfClass:UIAlertController.class] && !sheet.isBeingPresented &&
                                                        [sheet.message containsString:@"未启用蜂窝模块"] &&
                                                        [sheet.message containsString:@"正在搜网。电路域未附着，分组域未附着"];
                                                }, 55, ^{
                                                    if (queries != 8 || prompts != 2) { finish(@"FAIL unsupported radio retry"); return; }
                                                    [fixtureNetwork release]; fixtureNetwork = nil;
                                                    waitForSheet(^BOOL{
                                                        return ![((UIAlertController *)nav.presentedViewController).message containsString:@"基带网络"];
                                                    }, 55, ^{
                                                        [observations addObject:@"verified missing radio / one real lookup / independent live NAS / removed stale network"];
                                                        finish(@"PASS");
                                                    }, @"FAIL stale network retained");
                                                }, @"FAIL true disabled radio or serving state missing");
                                            });
                                        }, @"FAIL removed-card response absent");
                                    }, @"FAIL interruption did not settle");
                                });
                            });
                        });
                    });
                });
            }];
            });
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
