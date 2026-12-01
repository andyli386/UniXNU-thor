/* The fourth program of the host test of the library of v263 (this Mac): the globe's switcher (v269).  The stand-ins
   are the controller of the input modes (as the lists were on the phone of v268: the Chinese Pinyin, the English and
   the emoji keyboard selectable, English current, the Chinese one the next to use), the switcher with its own list as
   UIKit made it there (English and the emoji keyboard: the Chinese one missing), and the input modes.  The switcher's
   method is asked as the globe asks it; the library lets UIKit's answer stand when the list is whole, and adds a
   selectable keyboard that the list lacks and asks again.  The program prints what the globe takes. */
#import <Foundation/Foundation.h>

@interface PongTestMode : NSObject
@property (nonatomic, strong) NSString *identifier;
@property (nonatomic) BOOL emoji;
@property (nonatomic, strong) id hardwareLayout;
@end

@implementation PongTestMode
- (BOOL)isEmojiInputMode { return self.emoji; }
@end

@interface UIKeyboardInputModeController : NSObject
+ (instancetype)sharedInputModeController;
@property (nonatomic, strong) NSArray<NSString *> *selectable;
@property (nonatomic, strong) NSArray<NSString *> *known;     /* the identifiers the controller has a mode for */
@property (nonatomic, strong) PongTestMode *current;
@property (nonatomic, strong) PongTestMode *planned;
@end

@implementation UIKeyboardInputModeController
+ (instancetype)sharedInputModeController
{
	static UIKeyboardInputModeController *one;
	if (!one) one = [[UIKeyboardInputModeController alloc] init];
	return one;
}
- (NSArray<NSString *> *)activeUserSelectableInputModeIdentifiers { return self.selectable; }
- (PongTestMode *)currentInputMode { return self.current; }
- (PongTestMode *)nextInputModeToUse { return self.planned; }
- (id)inputModeWithIdentifier:(NSString *)identifier
{
	if (![self.known containsObject:identifier]) return nil;
	PongTestMode *mode = [[PongTestMode alloc] init];
	mode.identifier = identifier;
	mode.emoji = [identifier hasPrefix:@"emoji"];
	if ([identifier containsString:@";hw="]) mode.hardwareLayout = @"US";
	return mode;
}
@end

@interface UIInputSwitcher : NSObject
@property (nonatomic, strong) NSArray<NSString *> *availableInputModes;
@property (nonatomic, strong) NSString *selectedIdentifier;
- (NSString *)inputModeIdentifierWithNextFlag:(BOOL)next;
@end

@implementation UIInputSwitcher
- (NSString *)inputModeIdentifierWithNextFlag:(BOOL)next
{
	if (!next) return nil;
	UIKeyboardInputModeController *controller = [UIKeyboardInputModeController sharedInputModeController];
	NSString *identifier = controller.planned.identifier;
	if (identifier && [self.availableInputModes containsObject:identifier]) return identifier;
	NSUInteger at = [self.availableInputModes indexOfObject:self.selectedIdentifier];
	return self.availableInputModes[(at + 1) % self.availableInputModes.count];
}
@end

/* v270: the star of the application, which hands the globe key's touch-up on; it counts the calls. */
@interface UIKeyboardLayoutStar : NSObject
@property (nonatomic) unsigned handed;
- (void)continueFromInternationalActionForTouchUp:(id)touch_up withActions:(id)actions timestamp:(double)timestamp interval:(double)interval
    didLongPress:(BOOL)long_press prevActions:(id)prev executionContext:(id)context;
@end

@implementation UIKeyboardLayoutStar
- (void)continueFromInternationalActionForTouchUp:(id)touch_up withActions:(id)actions timestamp:(double)timestamp interval:(double)interval
    didLongPress:(BOOL)long_press prevActions:(id)prev executionContext:(id)context
{
	(void)touch_up; (void)actions; (void)timestamp; (void)interval; (void)prev; (void)context;
	self.handed += long_press ? 100 : 1;
}
@end

static UIKeyboardInputModeController *controller;
static UIInputSwitcher *switcher;

static void take(const char *what, BOOL next)
{
	NSString *taken = [switcher inputModeIdentifierWithNextFlag:next];
	printf("%s: the globe takes %s; the switcher's list holds %s\n", what, taken.UTF8String ?: "(nothing)",
	    [switcher.availableInputModes componentsJoinedByString:@" | "].UTF8String);
}

int
main(void)
{
	@autoreleasepool {
		controller = [UIKeyboardInputModeController sharedInputModeController];
		NSString *zh = @"zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US", *en = @"en_US@sw=QWERTY;hw=Automatic", *emoji = @"emoji@sw=Emoji";
		controller.selectable = @[ zh, en, emoji ];
		controller.known = @[ zh, en, emoji ];
		controller.current = [controller inputModeWithIdentifier:en];
		controller.planned = [controller inputModeWithIdentifier:zh];
		switcher = [[UIInputSwitcher alloc] init];
		switcher.selectedIdentifier = en;

		/* the list of v268: English and the emoji keyboard, the Chinese one missing (as it was on the phone) */
		switcher.availableInputModes = @[ en, emoji ];
		take("1 the list lacks the Chinese keyboard (added, asked again)", YES);
		take("2 the list is whole now (UIKit's first answer stands)", YES);
		take("3 the other direction (the list is not touched)", NO);

		/* v270: the globe key's touch-up reaches the star's international action: a tap and a long press */
		UIKeyboardLayoutStar *star = [[UIKeyboardLayoutStar alloc] init];
		[star continueFromInternationalActionForTouchUp:nil withActions:nil timestamp:0 interval:0 didLongPress:NO prevActions:nil executionContext:nil];
		[star continueFromInternationalActionForTouchUp:nil withActions:nil timestamp:0 interval:0 didLongPress:YES prevActions:nil executionContext:nil];
		printf("6 the globe key's touch-up is handed on by the star: %u (a tap and a long press)\n", star.handed);

		/* a keyboard the controller has no mode for is selectable: not added, UIKit's answer stands */
		NSString *ghost = @"zz_ZZ-Ghost@sw=Ghost";
		controller.selectable = @[ ghost, en, emoji ];
		switcher.availableInputModes = @[ en, emoji ];
		take("4 a selectable keyboard the controller has no mode for (not added)", YES);

		/* only the emoji keyboard is missing: not added */
		controller.selectable = @[ zh, en, emoji ];
		switcher.availableInputModes = @[ en, zh ];
		take("5 only the emoji keyboard is missing (not added)", YES);
	}
	return 0;
}
