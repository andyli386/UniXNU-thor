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
static NSData *readSnapshot(CFStringRef key) {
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
    CFTypeRef result = readProperty(entry, key, NULL, 0);
    releaseEntry(entry);
    if (!result) return nil;
    NSData *data = CFGetTypeID(result) == CFDataGetTypeID() ? [[(NSData *)result copy] autorelease] : nil;
    CFRelease(result);
    return data;
}

static NSData *readServingState(void) {
    return readSnapshot(CFSTR("thor-nas-status-v1"));
}

static NSString *describeServingState(NSData *network) {
    if (network.length != 4) return nil;
    const uint8_t *b = network.bytes;
    if (b[0] != 1 || b[1] > 4 || b[2] > 2 || b[3] > 2) return nil;
    NSArray *registration = @[@"未注册", @"已注册", @"正在搜网", @"注册被拒绝", @"注册状态未知"];
    NSArray *attach = @[@"状态未知", @"已附着", @"未附着"];
    return [NSString stringWithFormat:@"基带网络：%@。电路域%@，分组域%@。", registration[b[1]], attach[b[2]], attach[b[3]]];
}

static NSData *readSlots(void) {
    NSData *data = readSnapshot(CFSTR("thor-sim-status-v1"));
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

// Read only the service classes visible to this process. A missing lookup API or
// failed enumeration is unknown (-1), distinct from an empty registry match.
static void reportRadioPrerequisites(void) {
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        void *mg = dlopen("/usr/lib/libMobileGestalt.dylib", RTLD_LOCAL | RTLD_LAZY);
        typedef CFTypeRef (*Answer)(CFStringRef);
        Answer answer = mg ? (Answer)dlsym(mg, "MGCopyAnswer") : NULL;
        CFTypeRef value = answer ? answer(CFSTR("HasBaseband")) : NULL;
        int capability = -1;
        if (value && CFGetTypeID(value) == CFBooleanGetTypeID())
            capability = CFBooleanGetValue((CFBooleanRef)value);
        if (value) CFRelease(value);

        void *io = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_LOCAL | RTLD_LAZY);
        typedef CFMutableDictionaryRef (*Match)(const char *);
        typedef kern_return_t (*Services)(mach_port_t, CFDictionaryRef, mach_port_t *);
        typedef mach_port_t (*Next)(mach_port_t);
        typedef kern_return_t (*Release)(mach_port_t);
        Match match = io ? (Match)dlsym(io, "IOServiceMatching") : NULL;
        Services services = io ? (Services)dlsym(io, "IOServiceGetMatchingServices") : NULL;
        Next next = io ? (Next)dlsym(io, "IOIteratorNext") : NULL;
        Release release = io ? (Release)dlsym(io, "IOObjectRelease") : NULL;
        const char *classes[] = {"AppleBasebandPCIControl", "AppleBasebandPCIInterface", "AppleBaseband", "IOResources"};
        int available[] = {-1, -1, -1, -1};
        kern_return_t status[] = {KERN_FAILURE, KERN_FAILURE, KERN_FAILURE, KERN_FAILURE};
        if (match && services && next && release) {
            for (unsigned i = 0; i < 4; ++i) {
                CFMutableDictionaryRef query = match(classes[i]);
                mach_port_t iterator = MACH_PORT_NULL;
                if (!query) continue;
                status[i] = services(MACH_PORT_NULL, query, &iterator);
                if (status[i] != KERN_SUCCESS) continue;
                // Darwin 24 also returns success with a null iterator for an empty match.
                if (!iterator) { available[i] = 0; continue; }
                mach_port_t first = next(iterator);
                available[i] = first != MACH_PORT_NULL;
                if (first) release(first);
                release(iterator);
            }
        }
        char line[240];
        int n = snprintf(line, sizeof line,
                         "Pong Settings: v299 SIM radio hasBaseband=%d pciControl=%d pciInterface=%d board=%d resources=%d kr=%x/%x/%x/%x",
                         capability, available[0], available[1], available[2], available[3],
                         (unsigned)status[0], (unsigned)status[1], (unsigned)status[2], (unsigned)status[3]);
        if (n > 0 && (size_t)n < sizeof line)
            (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)n);
    });
}

// Read the port's native telephony capability table in the calling process.
static BOOL reportsNoCellularModule(void) {
    static BOOL unavailable;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        void *handle = dlopen("/usr/lib/libTelephonyCapabilities.dylib", RTLD_LOCAL | RTLD_LAZY);
        typedef int (*ModuleType)(void);
        typedef bool (*SupportsCell)(void);
        ModuleType module = handle ? (ModuleType)dlsym(handle, "_ZN12capabilities2ct18getRadioModuleTypeEv") : NULL;
        SupportsCell cell = handle ? (SupportsCell)dlsym(handle, "_ZN12capabilities2ct17supportsCellRadioEv") : NULL;
        const int type = module ? module() : -1;
        const int supported = cell ? (int)cell() : -1;
        unavailable = type == 0 && supported == 0;
        char line[112];
        int n = snprintf(line, sizeof line, "Pong Settings: v301 telephony moduleType=%d supportsCellRadio=%d",
                         type, supported);
        if (n > 0 && (size_t)n < sizeof line)
            (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)n);
    });
    return unavailable;
}

static id<ThorSystemPINClient> thorNewPINClient(void) {
    static Class cls;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        (void)dlopen("/System/Library/Frameworks/CoreTelephony.framework/CoreTelephony", RTLD_LAZY | RTLD_LOCAL);
        cls = objc_lookUpClass("CoreTelephonyClient");
    });
    if (![cls instancesRespondToSelector:@selector(initWithQueue:)]) return nil;
    return [(id<ThorSystemPINClient>)[cls alloc] initWithQueue:dispatch_get_global_queue(QOS_CLASS_UTILITY, 0)];
}

static char entryKey, snapshotKey, networkSnapshotKey, slotActionsKey, cellularActionKey;
static void reportEntry(const char *stage) {
    char line[80];
    int n = snprintf(line, sizeof line, "Pong Settings: v295 SIM entry %s", stage);
    if (n > 0 && (size_t)n < sizeof line)
        (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)n);
}

@interface ThorSIMStatus : NSObject {
    NSUInteger _refreshSerial;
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
- (BOOL)canUseWindow:(UIWindow *)window {
    return window && !window.hidden && window.alpha > 0 && window.windowLevel == UIWindowLevelNormal &&
           window.rootViewController && window.rootViewController.viewIfLoaded.window == window;
}
- (UIWindow *)settingsWindow {
    UIApplication *app = UIApplication.sharedApplication;
    UIWindow *candidate = nil;
    for (UIScene *scene in app.connectedScenes) {
        if (![scene isKindOfClass:UIWindowScene.class] ||
            (scene.activationState != UISceneActivationStateForegroundActive &&
             scene.activationState != UISceneActivationStateForegroundInactive)) continue;
        for (UIWindow *window in ((UIWindowScene *)scene).windows) {
            if (![self canUseWindow:window]) continue;
            if (window.isKeyWindow) return window;
            if (!candidate) candidate = window;
        }
    }
    if (!candidate && [app.delegate respondsToSelector:@selector(window)]) {
        UIWindow *window = app.delegate.window;
        if ([self canUseWindow:window]) candidate = window;
    }
    return candidate;
}
- (UIViewController *)visibleController {
    UIViewController *vc = [self settingsWindow].rootViewController;
    while (vc.presentedViewController) vc = vc.presentedViewController;
    return vc;
}
- (void)deactivate {
    ++_refreshSerial;
    ++_promptSerial;
    _promptPending = NO;
    _promptNotice = nil;
}
- (void)tapEntry:(UIButton *)sender {
    if (!sender.window) return;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ reportEntry("tapped"); });
    [self showStatus];
}
- (void)installButton {
    UIWindow *window = [self settingsWindow];
    if (!window) {
        static dispatch_once_t waiting;
        dispatch_once(&waiting, ^{ reportEntry("awaiting-window"); });
        return;
    }
    UIViewController *root = window.rootViewController;
    UIView *host = root.view;
    UIButton *button = objc_getAssociatedObject(root, &entryKey);
    if (button.superview == host) {
        if (host.subviews.lastObject != button) [host bringSubviewToFront:button];
        return;
    }
    if (!button) {
        UIButtonConfiguration *config = [UIButtonConfiguration tintedButtonConfiguration];
        config.title = @"SIM 卡与 PIN";
        button = [UIButton buttonWithConfiguration:config primaryAction:nil];
        button.accessibilityIdentifier = @"ThorSIMStatusEntry";
        [button addTarget:self action:@selector(tapEntry:) forControlEvents:UIControlEventTouchUpInside];
        button.translatesAutoresizingMaskIntoConstraints = NO;
        objc_setAssociatedObject(root, &entryKey, button, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
        UIEdgeInsets insets = root.additionalSafeAreaInsets;
        insets.bottom += 52;
        root.additionalSafeAreaInsets = insets;
    }
    [host addSubview:button];
    UILayoutGuide *safe = window.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [button.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:16],
        [button.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-16],
        [button.bottomAnchor constraintEqualToAnchor:safe.bottomAnchor constant:-4],
        [button.heightAnchor constraintEqualToConstant:44]
    ]];
    static dispatch_once_t once;
    dispatch_once(&once, ^{ reportEntry("attached"); });
}
- (void)reportPrompt:(const char *)event slot:(unsigned)slot {
    char line[96];
    int n = snprintf(line, sizeof line, "Pong Settings: v294 SIM PIN prompt slot=%u %s", slot, event);
    if (n > 0 && (size_t)n < sizeof line)
        (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)n);
}
- (void)reportService:(const char *)stage slot:(unsigned)slot error:(NSError *)error {
    const char *domain = "none";
    if (error) {
        domain = "other";
        for (NSString *known in @[NSPOSIXErrorDomain, NSCocoaErrorDomain, NSOSStatusErrorDomain,
                                  @"kCTErrorDomain", @"com.apple.coretelephony", @"NSMachErrorDomain"]) {
            if ([error.domain isEqualToString:known]) { domain = known.UTF8String; break; }
        }
    }
    char line[160];
    int n = snprintf(line, sizeof line, "Pong Settings: v298 SIM slot=%u stage=%s domain=%s code=%ld",
                     slot, stage, domain, (long)error.code);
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
            [self updateSheet:alert snapshot:readSlots() network:readServingState()];
            return;
        }
    }
    [self showStatus];
}
- (void)resolvePIN:(unsigned)slot serial:(NSUInteger)serial {
    if (serial != _promptSerial || UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return;
    UIViewController *visible = [self visibleController];
    if (!visible || ([visible isKindOfClass:UIAlertController.class] && [visible.title isEqualToString:@"Thor SIM 状态"])) {
        // The action runs before UIKit has necessarily begun dismissing its alert.
        // The request's existing deadline also bounds this check.
        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 50 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
            [self resolvePIN:slot serial:serial];
        });
        return;
    }
    if ([visible isKindOfClass:UIAlertController.class]) {
        [self finishPrompt:serial notice:@"请先关闭当前弹窗，再打开 SIM 卡与 PIN。"];
        return;
    }
    [self queryPIN:slot serial:serial retryAllowed:YES];
}
- (void)queryPIN:(unsigned)slot serial:(NSUInteger)serial retryAllowed:(BOOL)retry {
    if (serial != _promptSerial || UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return;
    if (!thorCanRequestPIN(readSlots(), slot)) {
        [self finishPrompt:serial notice:@"卡状态已变化，请重新查看。"];
        return;
    }
    [self reportService:retry ? "query-subscriptions" : "retry-subscriptions" slot:slot error:nil];
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        reportRadioPrerequisites();
        BOOL noCellularModule = reportsNoCellularModule();
        id<ThorSystemPINClient> client = [(id)thorNewPINClient() autorelease];
        if (![(id)client respondsToSelector:@selector(getSubscriptionInfo:)] ||
            ![(id)client respondsToSelector:@selector(promptForSIMUnlock:completion:)]) {
            dispatch_async(dispatch_get_main_queue(), ^{
                if (serial != _promptSerial) return;
                [self reportService:"unavailable" slot:slot error:nil];
                [self finishPrompt:serial notice:@"当前电话服务无法查询此卡。"];
            });
            return;
        }
        [client getSubscriptionInfo:^(id<ThorSubscriptionList> info, NSError *queryError) {
            dispatch_async(dispatch_get_main_queue(), ^{
                if (serial != _promptSerial || UIApplication.sharedApplication.applicationState != UIApplicationStateActive) return;
                if (queryError) {
                    [self reportService:"subscription-error" slot:slot error:queryError];
                    BOOL interrupted = [queryError.domain isEqualToString:NSCocoaErrorDomain] &&
                                       queryError.code == NSXPCConnectionInterrupted;
                    if (interrupted && noCellularModule) {
                        [self reportService:"native-radio-unavailable" slot:slot error:queryError];
                        [self finishPrompt:serial notice:@"卡槽需要 PIN。系统电话服务未启用蜂窝模块，当前无法打开系统密码窗口。"];
                        return;
                    }
                    if (interrupted && retry) {
                        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 250 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^{
                            [self queryPIN:slot serial:serial retryAllowed:NO];
                        });
                        return;
                    }
                    [self finishPrompt:serial notice:interrupted ?
                        @"卡槽等待输入 PIN，但电话服务连接中断，无法打开系统密码窗口。" :
                        @"电话服务读取订阅失败，未能打开系统 PIN 输入窗口。"];
                    return;
                }
                BOOL ambiguous = NO;
                id context = thorSubscriptionForSlot(info, slot, &ambiguous);
                if (!context || !thorCanRequestPIN(readSlots(), slot)) {
                    const char *stage = context ? "state-changed" : (ambiguous ? "slot-ambiguous" : "slot-unlisted");
                    [self reportService:stage slot:slot error:nil];
                    NSString *notice = context ? @"卡状态已变化，请重新查看。" :
                        (ambiguous ? @"电话服务为同一卡槽返回多个订阅，无法确定应解锁哪张卡。" :
                         @"基带已识别此卡，但电话服务还未提供此卡槽的订阅，暂时无法打开系统 PIN 输入窗口。");
                    [self finishPrompt:serial notice:notice];
                    return;
                }
                [self reportService:"native-requested" slot:slot error:nil];
                [client promptForSIMUnlock:context completion:^(NSError *error) {
                    dispatch_async(dispatch_get_main_queue(), ^{
                        [self reportService:error ? "native-error" : "acknowledged" slot:slot error:error];
                        if (serial != _promptSerial) return;
                        if (error) {
                            [self finishPrompt:serial notice:@"电话服务已找到此卡，但未能打开系统 PIN 输入窗口。"];
                        } else {
                            // Acknowledgement ends our request. The system owns presentation.
                            ++_promptSerial;
                            _promptPending = NO;
                            _promptNotice = nil;
                        }
                    });
                }];
            });
        }];
    });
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
    dispatch_async(dispatch_get_main_queue(), ^{ [self resolvePIN:slot serial:serial]; });
}
- (void)updateSheet:(UIAlertController *)sheet snapshot:(NSData *)snapshot network:(NSData *)network {
    objc_setAssociatedObject(sheet, &networkSnapshotKey, network, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    objc_setAssociatedObject(sheet, &snapshotKey, snapshot, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    NSMutableArray *lines = [NSMutableArray array];
    if (snapshot) {
        const uint8_t *bytes = snapshot.bytes;
        for (unsigned i = 0; i < bytes[1]; ++i)
            [lines addObject:[NSString stringWithFormat:@"逻辑卡槽 %u　%@", i+1, describeSlot(bytes+2+i*10)]];
    }
    if (!lines.count) [lines addObject:@"尚未收到有效的基带卡状态。请稍后再查看。"];
    NSString *serving = describeServingState(network);
    if (serving) [lines addObject:serving];
    if (_promptNotice) [lines addObject:_promptNotice];
    if (_promptPending) [lines addObject:@"正在请求系统打开 SIM PIN 输入窗口…"];
    sheet.message = [lines componentsJoinedByString:@"\n\n"];
    NSMutableDictionary *actions = objc_getAssociatedObject(sheet, &slotActionsKey);
    if (!actions) {
        actions = [NSMutableDictionary dictionary];
        objc_setAssociatedObject(sheet, &slotActionsKey, actions, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    for (unsigned slot = 1; slot <= 2; ++slot) {
        BOOL eligible = !_promptPending && thorCanRequestPIN(snapshot, slot);
        UIAlertAction *action = actions[@(slot)];
        if (eligible && !action) {
            NSString *title = [NSString stringWithFormat:@"卡槽 %u · 输入 SIM PIN", slot];
            action = [UIAlertAction actionWithTitle:title style:UIAlertActionStyleDefault
                handler:^(__unused UIAlertAction *sender) { [self requestPIN:slot]; }];
            actions[@(slot)] = action;
            [sheet addAction:action];
        }
        action.enabled = eligible;
    }
    BOOL locked = NO;
    const uint8_t *bytes = snapshot.bytes;
    for (unsigned i = 0; bytes && i < bytes[1]; ++i) {
        const uint8_t *s = bytes + 2 + i * 10;
        if (s[0] == 1 && s[2] != 255 && s[7] != 5 &&
            (s[4] == 2 || s[4] == 3 || s[7] == 1 || s[7] == 4)) locked = YES;
    }
    UIAlertAction *cellular = objc_getAssociatedObject(sheet, &cellularActionKey);
    if (locked && !cellular) {
        cellular = [UIAlertAction actionWithTitle:@"打开系统蜂窝设置" style:UIAlertActionStyleDefault
            handler:^(__unused UIAlertAction *action) {
                NSURL *url = [NSURL URLWithString:@"prefs:root=MOBILE_DATA_SETTINGS_ID"];
                [UIApplication.sharedApplication openURL:url options:@{} completionHandler:nil];
            }];
        [sheet addAction:cellular];
        objc_setAssociatedObject(sheet, &cellularActionKey, cellular, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    }
    cellular.enabled = locked;
}
- (void)refreshSheet:(UIAlertController *)sheet serial:(NSUInteger)serial {
    if (serial != _refreshSerial || UIApplication.sharedApplication.applicationState != UIApplicationStateActive ||
        [self visibleController] != sheet || sheet.isBeingDismissed) return;
    NSData *next = readSlots();
    NSData *last = objc_getAssociatedObject(sheet, &snapshotKey);
    NSData *network = readServingState();
    NSData *previousNetwork = objc_getAssociatedObject(sheet, &networkSnapshotKey);
    if ((last != next && ![last isEqual:next]) ||
        (previousNetwork != network && ![previousNetwork isEqual:network]))
        [self updateSheet:sheet snapshot:next network:network];
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        [self refreshSheet:sheet serial:serial];
    });
}
- (void)resumeSheet {
    UIViewController *visible = [self visibleController];
    if ([visible isKindOfClass:UIAlertController.class] && objc_getAssociatedObject(visible, &slotActionsKey)) {
        UIAlertController *sheet = (UIAlertController *)visible;
        [self updateSheet:sheet snapshot:readSlots() network:readServingState()];
        [self refreshSheet:sheet serial:++_refreshSerial];
    }
}
- (void)showStatus {
    UIViewController *vc = [self visibleController];
    if (!vc || [vc isKindOfClass:UIAlertController.class]) return;
    UIAlertController *sheet = [UIAlertController alertControllerWithTitle:@"Thor SIM 状态"
                                    message:nil preferredStyle:UIAlertControllerStyleAlert];
    [self updateSheet:sheet snapshot:readSlots() network:readServingState()];
    [sheet addAction:[UIAlertAction actionWithTitle:@"完成" style:UIAlertActionStyleCancel handler:nil]];
    [vc presentViewController:sheet animated:YES completion:^{
        [self refreshSheet:sheet serial:++_refreshSerial];
    }];
}
@end

void thorInstallSIMStatus(void) {
    // The caller already checked the executable name and the main thread.
    // The bundle and its first content window may not exist in the constructor.
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        NSNotificationCenter *center = NSNotificationCenter.defaultCenter;
        [center addObserverForName:NSBundleDidLoadNotification object:nil queue:nil
            usingBlock:^(__unused NSNotification *note) { installLockedPlanQueries(); }];
        installLockedPlanQueries();
        ThorSIMStatus *status = [ThorSIMStatus shared];
        for (NSNotificationName name in @[UIApplicationDidBecomeActiveNotification, UISceneDidActivateNotification,
                                          UIWindowDidBecomeKeyNotification, UIWindowDidBecomeVisibleNotification]) {
            [center addObserverForName:name object:nil queue:NSOperationQueue.mainQueue
                usingBlock:^(NSNotification *note) {
                    dispatch_async(dispatch_get_main_queue(), ^{ [status installButton]; });
                    if ([note.name isEqual:UIApplicationDidBecomeActiveNotification]) {
                        [status resumeSheet];
                        // Settings can replace its launch controller after the scene is active.
                        dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 2 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{
                            if (UIApplication.sharedApplication.applicationState == UIApplicationStateActive)
                                [status installButton];
                        });
                    }
                }];
        }
        [center addObserverForName:UIApplicationWillResignActiveNotification object:nil queue:NSOperationQueue.mainQueue
            usingBlock:^(__unused NSNotification *note) { [status deactivate]; }];
        reportEntry("registered");
        dispatch_async(dispatch_get_main_queue(), ^{ [status installButton]; });
    });
}
void thorSIMDidNavigate(void) {
    installLockedPlanQueries();
    dispatch_async(dispatch_get_main_queue(), ^{ [[ThorSIMStatus shared] installButton]; });
}
