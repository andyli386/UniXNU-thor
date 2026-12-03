// SPDX-License-Identifier: BSD-2-Clause-Patent
#import <UIKit/UIKit.h>
#import <dlfcn.h>
#import <mach/mach.h>
#import <stdint.h>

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

@interface ThorSIMStatus : NSObject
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
- (void)installButton {
    UIViewController *vc = [self visibleController];
    if (!vc || !vc.navigationController || [vc isKindOfClass:UIAlertController.class]) return;
    NSArray *before = vc.navigationItem.rightBarButtonItems ?: @[];
    for (UIBarButtonItem *item in before) if (item.target == self) return;
    UIBarButtonItem *button = [[[UIBarButtonItem alloc] initWithTitle:@"SIM 状态" style:UIBarButtonItemStylePlain
                                                              target:self action:@selector(showStatus)] autorelease];
    vc.navigationItem.rightBarButtonItems = [before arrayByAddingObject:button];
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
    UIAlertController *sheet = [UIAlertController alertControllerWithTitle:@"Thor SIM 状态"
                                    message:[lines componentsJoinedByString:@"\n\n"] preferredStyle:UIAlertControllerStyleAlert];
    if (snapshot) {
        const uint8_t *bytes = snapshot.bytes;
        BOOL locked = NO;
        for (unsigned i = 0; i < bytes[1]; ++i) {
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
    ThorSIMStatus *status = [ThorSIMStatus shared];
    [NSNotificationCenter.defaultCenter addObserverForName:UIApplicationDidBecomeActiveNotification object:nil
        queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *unused __attribute__((unused))) {
            dispatch_async(dispatch_get_main_queue(), ^{ [status installButton]; });
        }];
    dispatch_async(dispatch_get_main_queue(), ^{ [status installButton]; });
}
void thorSIMDidNavigate(void) {
    dispatch_async(dispatch_get_main_queue(), ^{ [[ThorSIMStatus shared] installButton]; });
}
