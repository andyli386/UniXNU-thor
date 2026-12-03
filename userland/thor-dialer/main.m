// SPDX-License-Identifier: MIT
#ifdef THOR_DIALER_TEST
#import <Foundation/Foundation.h>
#else
#import <UIKit/UIKit.h>
#endif

static NSString *dialNumber(NSString *text) {
    NSMutableString *out = [NSMutableString string];
    NSUInteger digits = 0;
    for (NSUInteger i = 0; i < text.length; ++i) {
        unichar c = [text characterAtIndex:i];
        if (c >= '0' && c <= '9') {
            if (++digits > 15) return nil;
            [out appendFormat:@"%C", c];
        } else if (c == '+' && out.length == 0) {
            [out appendString:@"+"];
        } else if (c != ' ' && c != '-' && c != '(' && c != ')') {
            return nil;
        }
    }
    return digits ? out : nil;
}

#ifndef THOR_DIALER_TEST
@interface Dialer : UIViewController
@property(nonatomic,strong) UITextField *number;
@property(nonatomic,strong) UIButton *call;
@property(nonatomic,strong) UILabel *status;
@end

@implementation Dialer
- (void)viewDidLoad {
    [super viewDidLoad];
    self.title = @"拨号";
    self.view.backgroundColor = UIColor.systemGroupedBackgroundColor;
    UILabel *label = [UILabel new];
    label.text = @"电话号码";
    label.font = [UIFont preferredFontForTextStyle:UIFontTextStyleHeadline];
    label.adjustsFontForContentSizeCategory = YES;
    self.number = [UITextField new];
    self.number.placeholder = @"输入号码或粘贴号码";
    self.number.accessibilityLabel = label.text;
    self.number.textContentType = UITextContentTypeTelephoneNumber;
    self.number.keyboardType = UIKeyboardTypePhonePad;
    self.number.borderStyle = UITextBorderStyleRoundedRect;
    self.number.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle2];
    self.number.adjustsFontForContentSizeCategory = YES;
    self.number.clearButtonMode = UITextFieldViewModeWhileEditing;
    [self.number addTarget:self action:@selector(edited) forControlEvents:UIControlEventEditingChanged];
    self.call = [UIButton buttonWithType:UIButtonTypeSystem];
    UIButtonConfiguration *config = UIButtonConfiguration.filledButtonConfiguration;
    config.title = @"拨号";
    config.image = [UIImage systemImageNamed:@"phone"];
    config.imagePadding = 9;
    self.call.configuration = config;
    [self.call addTarget:self action:@selector(dial) forControlEvents:UIControlEventTouchUpInside];
    self.call.enabled = NO;
    self.status = [UILabel new];
    self.status.font = [UIFont preferredFontForTextStyle:UIFontTextStyleFootnote];
    self.status.adjustsFontForContentSizeCategory = YES;
    self.status.textColor = UIColor.secondaryLabelColor;
    self.status.numberOfLines = 0;
    UIStackView *form = [[UIStackView alloc] initWithArrangedSubviews:@[label,self.number,self.call,self.status]];
    form.axis = UILayoutConstraintAxisVertical;
    form.spacing = 14;
    form.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:form];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [form.topAnchor constraintEqualToAnchor:safe.topAnchor constant:24],
        [form.leadingAnchor constraintEqualToAnchor:self.view.layoutMarginsGuide.leadingAnchor],
        [form.trailingAnchor constraintEqualToAnchor:self.view.layoutMarginsGuide.trailingAnchor],
        [self.number.heightAnchor constraintGreaterThanOrEqualToConstant:48],
        [self.call.heightAnchor constraintGreaterThanOrEqualToConstant:46]
    ]];
}
- (void)edited {
    self.status.text = nil;
    self.call.enabled = dialNumber(self.number.text) != nil;
}
- (void)dial {
    NSString *number = dialNumber(self.number.text);
    if (!number || !self.call.enabled) return;
    self.call.enabled = NO;
    NSURL *url = [NSURL URLWithString:[@"tel:" stringByAppendingString:number]];
    [UIApplication.sharedApplication openURL:url options:@{} completionHandler:^(BOOL accepted) {
        self.call.enabled = dialNumber(self.number.text) != nil;
        self.status.text = accepted ? nil : @"系统通话服务未能打开。";
    }];
}
@end

@interface SceneDelegate : UIResponder <UIWindowSceneDelegate>
@property(nonatomic,strong) UIWindow *window;
@end
@implementation SceneDelegate
- (void)scene:(UIScene *)scene willConnectToSession:(UISceneSession *)session options:(UISceneConnectionOptions *)options {
    if (![scene isKindOfClass:UIWindowScene.class]) return;
    self.window = [[UIWindow alloc] initWithWindowScene:(UIWindowScene *)scene];
    UINavigationController *nav = [[UINavigationController alloc] initWithRootViewController:[Dialer new]];
    nav.navigationBar.prefersLargeTitles = YES;
    self.window.rootViewController = nav;
    [self.window makeKeyAndVisible];
}
@end
@interface AppDelegate : UIResponder <UIApplicationDelegate>
@end
@implementation AppDelegate
@end
int main(int argc, char **argv) {
    @autoreleasepool { return UIApplicationMain(argc,argv,nil,NSStringFromClass(AppDelegate.class)); }
}
#endif
