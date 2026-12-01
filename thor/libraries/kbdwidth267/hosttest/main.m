/* The first program of the host test of the keyboard's width (this Mac): stand-ins of the screen traits and of the
   star of the keyboard.  The stand-in of the star answers with the width of the device's class (414), and counts
   what it was asked; the traits answer keyboardWidth, isFloating and isSplit.  The program prints what the library
   made of each question. */
#import <Foundation/Foundation.h>
#include <CoreGraphics/CoreGraphics.h>

@interface UIKBScreenTraits : NSObject
@property (nonatomic) double keyboardWidth;
@property (nonatomic, getter=isFloating) BOOL floating;
@property (nonatomic, getter=isSplit) BOOL split;
@end

@implementation UIKBScreenTraits
@end

@interface PongTestInputMode : NSObject
@property (nonatomic, strong) NSString *identifier;
@end

@implementation PongTestInputMode
@end

@interface UIKeyboardLayoutStar : NSObject
+ (CGSize)keyboardSizeForInputMode:(PongTestInputMode *)mode screenTraits:(UIKBScreenTraits *)traits keyboardType:(long long)type;
@end

static unsigned asked;

@implementation UIKeyboardLayoutStar
+ (CGSize)keyboardSizeForInputMode:(PongTestInputMode *)mode screenTraits:(UIKBScreenTraits *)traits keyboardType:(long long)type
{
	asked++;
	/* as on the phone: the width of the device's class; a keyboard type of 7 is made narrower still by its input mode */
	return CGSizeMake(type == 7 ? 360 : 414, 226);
}
@end

int
main(void)
{
	UIKBScreenTraits *screen = [[UIKBScreenTraits alloc] init];
	screen.keyboardWidth = 480;
	PongTestInputMode *mode = [[PongTestInputMode alloc] init];
	mode.identifier = @"en_US@sw=QWERTY;hw=Automatic";
	const CGSize whole = [UIKeyboardLayoutStar keyboardSizeForInputMode:mode screenTraits:screen keyboardType:0];
	screen.floating = YES;                   /* a floating keyboard is narrow by design: left as it is */
	const CGSize floating = [UIKeyboardLayoutStar keyboardSizeForInputMode:mode screenTraits:screen keyboardType:0];
	screen.floating = NO;
	screen.split = YES;                      /* so is a split keyboard */
	const CGSize split = [UIKeyboardLayoutStar keyboardSizeForInputMode:mode screenTraits:screen keyboardType:0];
	screen.split = NO;
	const CGSize narrow = [UIKeyboardLayoutStar keyboardSizeForInputMode:mode screenTraits:screen keyboardType:7];  /* raised too */
	const CGSize again = [UIKeyboardLayoutStar keyboardSizeForInputMode:mode screenTraits:screen keyboardType:0];
	const CGSize none = [UIKeyboardLayoutStar keyboardSizeForInputMode:mode screenTraits:nil keyboardType:0];
	printf("the stand-in was asked %u times; returned %.0f, %.0f, %.0f, %.0f, %.0f and %.0f points wide, %.0f high\n",
	    asked, whole.width, floating.width, split.width, narrow.width, again.width, none.width, whole.height);
	return 0;
}
