/* The sixth program of the host test of the library of v263 (this Mac): the look again (v270).  The star of the
   application is there when the library is loaded; the class of the globe's switcher is not.  On the phone that is
   what the keyboard's own process is like: no class of UIKit is there when the library is loaded, so nothing could be
   wrapped.  The program makes the class of the switcher two seconds in, as a class made at run time, and the library
   looks again once a second in its first seconds.  The star's method, wrapped when the library was loaded, must not be
   wrapped a second time (then the hook would call itself and the program would not end).  The program prints what it
   handed on and what the switcher answered.  v273: it lives fourteen seconds, until the library has measured in it the
   cost of a call into the kernel (at the twelfth tick), which its line must say is this process's. */
#import <Foundation/Foundation.h>
#import <objc/message.h>
#import <objc/runtime.h>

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

/* what the stand-in of the switcher answers, as a class made at run time answers */
static id
late_answer(id self, SEL command, BOOL next)
{
	(void)self; (void)command;
	return next ? @"emoji@sw=Emoji" : nil;
}

static UIKeyboardLayoutStar *star;

static void
tap(void)
{
	[star continueFromInternationalActionForTouchUp:nil withActions:nil timestamp:0 interval:0 didLongPress:NO prevActions:nil executionContext:nil];
}

int
main(void)
{
	@autoreleasepool {
		star = [[UIKeyboardLayoutStar alloc] init];
		tap();
		sleep(2);
		Class late = objc_allocateClassPair([NSObject class], "UIInputSwitcher", 0);
		class_addMethod(late, @selector(inputModeIdentifierWithNextFlag:), (IMP)late_answer, "@@:^B");
		objc_registerClassPair(late);
		id switcher = [[late alloc] init];
		NSString *first = ((id (*)(id, SEL, BOOL))objc_msgSend)(switcher, @selector(inputModeIdentifierWithNextFlag:), YES);
		/* the library looks again once a second: two seconds are enough for two looks.  v273: the program then lives
		 * on to its fourteenth second, for at its twelfth the library measures in this process what a call into the
		 * kernel costs and names the process in its line: until v272 the look again had written "again" over that name. */
		sleep(14);
		NSString *second = ((id (*)(id, SEL, BOOL))objc_msgSend)(switcher, @selector(inputModeIdentifierWithNextFlag:), YES);
		tap();
		printf("1 the star handed on %u touch-ups (one before the switcher's class was there, one after it came)\n", star.handed);
		printf("2 the switcher made at run time answers %s before the look again and %s after it\n", first.UTF8String, second.UTF8String);
	}
	return 0;
}
