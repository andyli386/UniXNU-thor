// SPDX-License-Identifier: BSD-2-Clause-Patent
#import <UIKit/UIKit.h>
#import <dlfcn.h>
#import <mach/mach.h>
#import <stdint.h>
#import <sys/sysctl.h>
#import "locked_plan_queries.h"
#import "sim_prompt.h"

// Read the same two-slot snapshot that the modem worker updates atomically.
// Dynamic lookup also lets Settings run on systems without the IOKit framework.
static NSData *readSlots(void) {
    typedef mach_port_t (*EntryFromPath)(mach_port_t, const char *);
    typedef CFTypeRef (*ReadProperty)(mach_port_t, CFStringRef, CFAllocatorRef, uint32_t);
    typedef kern_return_t (*ReleaseEntry)(mach_port_t);
    static EntryFromPath fromPath;
    static ReadProperty readProperty;
    static ReleaseEntry releaseEntry;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        void *handle = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_LOCAL | RTLD_LAZY);
        if (!handle) return;
        fromPath = (EntryFromPath)dlsym(handle, "IORegistryEntryFromPath");
        readProperty = (ReadProperty)dlsym(handle, "IORegistryEntryCreateCFProperty");
        releaseEntry = (ReleaseEntry)dlsym(handle, "IOObjectRelease");
    });
    if (!fromPath || !readProperty || !releaseEntry) return nil;
    mach_port_t entry = fromPath(MACH_PORT_NULL, "IODeviceTree:/chosen");
    if (!entry) return nil;
    CFTypeRef result = readProperty(entry, CFSTR("thor-sim-status-v1"), NULL, 0);
    releaseEntry(entry);
    if (!result) return nil;
    NSData *data = CFGetTypeID(result) == CFDataGetTypeID() ? [[(NSData *)result copy] autorelease] : nil;
    CFRelease(result);
    if (data.length != 22) return nil;
    const uint8_t *bytes = data.bytes;
    return bytes[0] == 1 && bytes[1] <= 2 ? data : nil;
}

@interface ThorPlanInstallLock : NSObject
@end
@implementation ThorPlanInstallLock
@end

// Read the modem-owned IOKit property for each decision. A SIM swap, unlock or
// missing snapshot immediately restores the native query; no CommCenter IPC here.
static BOOL deferLockedPlanQuery(unsigned query) {
    if (!thorOnlyLockedCards(readSlots())) return NO;
    static unsigned reported;
    if (!(reported & (1u << query))) { // Called only on the main thread.
        reported |= 1u << query;
        char line[96];
        int n = snprintf(line, sizeof line, "Pong Settings: v291 deferred optional carrier query %u on locked SIM", query);
        if (n > 0 && (size_t)n < sizeof line) (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)n);
    }
    return YES;
}

static BOOL deferLockedPlanRefresh(void) {
    if (!thorOnlyLockedCards(readSlots())) return NO;
    static dispatch_once_t onMain, onWorker;
    BOOL main = [NSThread isMainThread];
    dispatch_once(main ? &onMain : &onWorker, ^{
        char line[80];
        int n = snprintf(line, sizeof line, "Pong Settings: v293 deferred plan cache refresh thread=%s",
                         main ? "main" : "worker");
        if (n > 0 && (size_t)n < sizeof line)
            (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)n);
    });
    return YES;
}

static void installLockedPlanQueries(void) {
    static BOOL carrier, activation, refresh;
    @synchronized ([ThorPlanInstallLock class]) {
        if (!carrier) carrier = thorInstallPlanQuery(objc_lookUpClass("PSUICarrierSpaceManager"),
                             sel_registerName("supportsSweetgum"), 1, deferLockedPlanQuery);
        Class cache = objc_lookUpClass("PSUICellularPlanManagerCache");
        if (!refresh) refresh = thorInstallPlanRefresh(cache, deferLockedPlanRefresh);
        if (!activation) activation = thorInstallPlanQuery(cache,
                             sel_registerName("isActivationCodeFlowSupported"), 2, deferLockedPlanQuery);
    }
}

static NSString *describeSlot(const uint8_t *s) {
    if (s[0] == 0) return @"未检测到卡";
    if (s[0] == 2) return [NSString stringWithFormat:@"读卡异常（基带错误 %u）", s[1]];
    if (s[0] != 1 || s[2] == 255) return @"已检测到卡，尚未选定 SIM 应用";
    if (s[7] == 5) return @"卡已永久锁定，请联系运营商";
    if (s[4] == 6) return @"基带报告 SIM 应用无效";
    if (s[4] == 4) return @"等待运营商个性化锁状态";
    if (s[4] == 3 || s[7] == 4) {
        return s[9] == 255 ? @"需要 PUK" : [NSString stringWithFormat:@"需要 PUK，剩余 %u 次", s[9]];
    }
    if (s[4] == 5) return @"PIN 已锁定，等待基带报告解锁方式";
    if (s[4] == 2 || s[7] == 1) {
        NSString *name = s[6] == 1 ? @"通用 PIN" : @"SIM PIN";
        return s[8] == 255 ? [@"等待输入" stringByAppendingString:name] :
            [NSString stringWithFormat:@"等待输入 %@，剩余 %u 次", name, s[8]];
    }
    if (s[4] == 7) return @"SIM 应用已就绪";
    return @"SIM 应用正在初始化或状态未知";
}

// Prioritize PUK and permanent locks in the same order as the detailed status.
static NSString *lockTitle(NSData *data) {
    const uint8_t *bytes = data.bytes;
    if (!bytes) return nil;
    for (unsigned i = 0; i < bytes[1]; ++i) {
        const uint8_t *s = bytes + 2 + i * 10;
        if (s[0] != 1 || s[2] == 255) continue;
        if (s[7] == 5) return @"SIM 已锁定";
        if (s[4] == 4 || s[4] == 6) continue;
        if (s[4] == 3 || s[7] == 4) return @"需要 PUK";
        if (s[4] == 5) return @"SIM 已锁定";
        if (s[4] == 2 || s[7] == 1)
            return thorCanRequestPIN(data, i+1) ? @"输入 SIM PIN" : @"SIM PIN 状态";
    }
    return nil;
}
@interface ThorSIMStatus : NSObject {
    NSUInteger _generation;
    NSString *_buttonTitle;
    NSUInteger _promptSerial;
    BOOL _promptPending;
    NSString *_promptNotice; // Static localized messages; never holds user input.
}
@end
@implementation ThorSIMStatus
+ (instancetype)shared {
    static ThorSIMStatus *instance;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ instance = [ThorSIMStatus new]; });
    return instance;
}
- (UIViewController *)visibleController {
    for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if (![scene isKindOfClass:UIWindowScene.class] || scene.activationState != UISceneActivationStateForegroundActive) continue;
        for (UIWindow *window in ((UIWindowScene *)scene).windows) {
            if (!window.isKeyWindow) continue;
            UIViewController *vc = window.rootViewController;
            while (vc) {
                if (vc.presentedViewController) vc = vc.presentedViewController;
                else if ([vc isKindOfClass:UINavigationController.class]) vc = ((UINavigationController *)vc).visibleViewController;
                else if ([vc isKindOfClass:UISplitViewController.class]) vc = ((UISplitViewController *)vc).viewControllers.lastObject;
                else if ([vc isKindOfClass:UITabBarController.class]) vc = ((UITabBarController *)vc).selectedViewController;
                else break;
            }
            if (vc) return vc;
        }
    }
    return nil;
}
- (void)updateSnapshot:(NSUInteger)generation step:(NSUInteger)step {
    if (generation != _generation || UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        NSData *snapshot = readSlots();
        NSString *title = lockTitle(snapshot);
        dispatch_async(dispatch_get_main_queue(), ^{
            if (generation != _generation || UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return;
            [_buttonTitle release];
            _buttonTitle = [title copy];
            [self installButton];
            static const unsigned delays[] = {1, 3, 8, 20};
            if (!title && step < sizeof delays / sizeof delays[0])
                dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)delays[step] * NSEC_PER_SEC),
                    dispatch_get_main_queue(), ^{ [self updateSnapshot:generation step:step+1]; });
        });
    });
}
- (void)activate {
    installLockedPlanQueries();
    [_buttonTitle release];
    _buttonTitle = nil;
    [self installButton];
    [self updateSnapshot:++_generation step:0];
}
- (void)deactivate {
    ++_generation;
    ++_promptSerial;
    _promptPending = NO;
    _promptNotice = nil;
}
- (void)installButton {
    UIViewController *vc = [self visibleController];
    if (!vc || !vc.navigationController || [vc isKindOfClass:UIAlertController.class]) return;
    NSArray *before = vc.navigationItem.rightBarButtonItems ?: @[];
    NSString *title = _buttonTitle ?: @"SIM 卡与 PIN";
    for (UIBarButtonItem *item in before) if (item.target == self) { item.title = title; return; }
    UIBarButtonItem *button = [[[UIBarButtonItem alloc] initWithTitle:title style:UIBarButtonItemStylePlain
                                                              target:self action:@selector(showStatus)] autorelease];
    vc.navigationItem.rightBarButtonItems = [before arrayByAddingObject:button];
}
- (void)reportPrompt:(const char *)event slot:(unsigned)slot {
    char line[96];
    int n = snprintf(line, sizeof line, "Pong Settings: v294 SIM PIN prompt slot=%u %s", slot, event);
    if (n > 0 && (size_t)n < sizeof line)
        (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)n);
}
- (void)finishPrompt:(NSUInteger)serial notice:(NSString *)notice {
    if (serial != _promptSerial) return;
    ++_promptSerial;
    _promptPending = NO;
    _promptNotice = notice;
    if (UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return;
    // A local phone-service error can arrive while UIKit is dismissing the chooser.
    UIViewController *visible = [self visibleController];
    if ([visible isKindOfClass:UIAlertController.class]) {
        if ([visible isBeingDismissed]) {
            id<UIViewControllerTransitionCoordinator> transition = visible.transitionCoordinator;
            if ([transition animateAlongsideTransition:nil completion:^(__unused id<UIViewControllerTransitionCoordinatorContext> ctx) {
                if (_promptNotice == notice) [self showStatus];
            }]) return;
        } else if ([visible.title isEqualToString:@"Thor SIM 状态"]) {
            UIAlertController *alert = (UIAlertController *)visible;
            alert.message = notice;
            return;
        }
    }
    [self showStatus];
}
- (void)requestPIN:(unsigned)slot {
    if (_promptPending) return;
    NSUInteger serial = ++_promptSerial;
    _promptPending = YES;
    _promptNotice = nil;
    [self reportPrompt:"requested" slot:slot];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 8*NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        if (serial != _promptSerial) return;
        [self reportPrompt:"no-presentation-confirmed" slot:slot];
        [self finishPrompt:serial notice:@"尚未看到系统密码窗口。请查看当前卡状态，稍后可重试。"];
    });
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        static id<ThorSystemPINClient> client;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            (void)dlopen("/System/Library/Frameworks/CoreTelephony.framework/CoreTelephony", RTLD_LAZY | RTLD_LOCAL);
            Class cls = objc_lookUpClass("CoreTelephonyClient");
            if ([cls instancesRespondToSelector:@selector(initWithQueue:)])
                client = [(id<ThorSystemPINClient>)[cls alloc] initWithQueue:dispatch_get_global_queue(QOS_CLASS_UTILITY, 0)];
        });
        dispatch_async(dispatch_get_main_queue(), ^{
            if (serial != _promptSerial || UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return;
            BOOL sent = thorRequestPIN(readSlots(), slot, objc_lookUpClass("CTXPCServiceSubscriptionContext"), client, ^(NSError *error) {
                dispatch_async(dispatch_get_main_queue(), ^{
                    [self reportPrompt:(error ? "service-error" : "acknowledged") slot:slot];
                    if (error && serial == _promptSerial)
                        [self finishPrompt:serial notice:@"系统电话服务未能打开该卡的 PIN 输入窗口。"];
                });
            });
            if (!sent) {
                [self reportPrompt:"unavailable" slot:slot];
                [self finishPrompt:serial notice:@"卡状态已变化，或系统电话服务暂不可用。"];
            }
        });
    });
}
- (void)showStatus {
    UIViewController *vc = [self visibleController];
    if (!vc || [vc isKindOfClass:UIAlertController.class]) return;
    NSData *snapshot = readSlots();
    NSMutableArray *lines = [NSMutableArray array];
    if (snapshot) {
        const uint8_t *bytes = snapshot.bytes;
        for (unsigned i = 0; i < bytes[1]; ++i)
            [lines addObject:[NSString stringWithFormat:@"逻辑卡槽 %u　%@", i+1, describeSlot(bytes+2+i*10)]];
    }
    if (!lines.count) [lines addObject:@"尚未收到有效的基带卡状态。请稍后再查看。"];
    if (_promptNotice) [lines addObject:_promptNotice];
    if (_promptPending) [lines addObject:@"正在请求系统打开 SIM PIN 输入窗口…"];
    UIAlertController *sheet = [UIAlertController alertControllerWithTitle:@"Thor SIM 状态"
                                    message:[lines componentsJoinedByString:@"\n\n"] preferredStyle:UIAlertControllerStyleAlert];
    if (snapshot) {
        const uint8_t *bytes = snapshot.bytes;
        BOOL locked = NO;
        for (unsigned i = 0; i < bytes[1]; ++i) {
            unsigned slot = i+1;
            if (!_promptPending && thorCanRequestPIN(snapshot, slot)) {
                NSString *label = [NSString stringWithFormat:@"卡槽 %u · 输入 SIM PIN", slot];
                [sheet addAction:[UIAlertAction actionWithTitle:label style:UIAlertActionStyleDefault
                    handler:^(__unused UIAlertAction *action) {
                        [self requestPIN:slot];
                    }]];
            }
            const uint8_t *s = bytes + 2 + i * 10;
            if (s[0] == 1 && s[2] != 255 && s[7] != 5 &&
                (s[4] == 2 || s[4] == 3 || s[7] == 1 || s[7] == 4)) locked = YES;
        }
        if (locked) [sheet addAction:[UIAlertAction actionWithTitle:@"打开系统蜂窝设置"
            style:UIAlertActionStyleDefault handler:^(__unused UIAlertAction *action) {
                NSURL *url = [NSURL URLWithString:@"prefs:root=MOBILE_DATA_SETTINGS_ID"];
                [UIApplication.sharedApplication openURL:url options:@{} completionHandler:nil];
            }]];
    }
    [sheet addAction:[UIAlertAction actionWithTitle:@"完成" style:UIAlertActionStyleCancel handler:nil]];
    [vc presentViewController:sheet animated:YES completion:nil];
}
@end

void thorInstallSIMStatus(void) {
    if (![NSBundle.mainBundle.bundleIdentifier isEqualToString:@"com.apple.Preferences"]) return;
    [NSNotificationCenter.defaultCenter addObserverForName:NSBundleDidLoadNotification object:nil queue:nil
        usingBlock:^(__unused NSNotification *note) { installLockedPlanQueries(); }];
    installLockedPlanQueries();
    ThorSIMStatus *status = [ThorSIMStatus shared];
    [NSNotificationCenter.defaultCenter addObserverForName:UIApplicationDidBecomeActiveNotification object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *unused __attribute__((unused))) {
            dispatch_async(dispatch_get_main_queue(), ^{ [status activate]; });
        }];
    [NSNotificationCenter.defaultCenter addObserverForName:UIApplicationWillResignActiveNotification object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(__unused NSNotification *note) { [status deactivate]; }];
    dispatch_async(dispatch_get_main_queue(), ^{
        if (UIApplication.sharedApplication.applicationState == UIApplicationStateActive) [status activate];
    });
}
void thorSIMDidNavigate(void) {
    installLockedPlanQueries();
    dispatch_async(dispatch_get_main_queue(), ^{ [[ThorSIMStatus shared] installButton]; });
}
