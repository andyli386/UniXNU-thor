/* Host test of the library of v263 (this Mac).  A thread named pong.burn runs a chain of three calls down to a loop
   for thirteen seconds; another thread posts the notification pong.storm as fast as it can from pong_post_site
   meanwhile; short-lived threads come and go; the main thread runs the main queue, as an application's does.

   The library wraps four methods of the keyboard's host views and reads them a quarter of a second after UIKit's last
   change: the stand-ins here are a window (UIRemoteKeyboardWindow, which does not define setFrame: itself: the
   inherited one is wrapped) and a host view (UIInputSetHostView, with its own setFrame: and layoutSubviews; there is
   no UIKeyboardViewControllerView, so three of the four methods are wrapped).  On the main queue the window and the
   view are placed, the view is laid out twice with two views below it (one of them with a view of its own); half a
   second later one of them is moved and the view laid out twice again; then the view is laid out twice with nothing
   changed.

   The library also wraps six methods of UIKeyboardLayoutStar, the layout of the keyboard where it is drawn: the
   stand-ins here are a star under the host view with a keyplane view, a key "123", and stand-ins of the screen traits,
   of a touch and of the context of a keyplane change.  The star is shown (with the traits and its input mode), laid out, hit-tested,
   changed to another keyplane, changed with a context, and laid out again.  Two other programs end by an abort: an
   uncaught exception and a call of abort.  run.sh reads what the library reports and compares it with these
   rectangles.  The controller of the keyboard's input modes is a stand-in too: it is asked once for the next input
   mode, with the lists as they were on the phone in v261 (an English keyboard and emoji enabled with a Chinese one, the
   Chinese one planned as next).  The program asks for the mach port guard exceptions that iOS delivers (this Mac
   does not by default) and listens for them: the library's test of v263 (a thread that ends between the listing of
   the threads and the watch) must name no port it has no right to; the library of v262 did, and it ended SpringBoard
   on the phone.  The functions are external so that dladdr of this Mac names them. */
#import <CoreGraphics/CoreGraphics.h>
#import <Foundation/Foundation.h>
#import <mach/exception_types.h>
#import <mach/mach.h>
#include <dispatch/dispatch.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <unistd.h>

#define BURN_MS 13000

__attribute__((noinline)) void pong_burn_leaf(volatile unsigned *counter);
__attribute__((noinline)) void pong_burn_three(volatile unsigned *counter);
__attribute__((noinline)) void pong_burn_one(volatile unsigned *counter);
__attribute__((noinline)) void pong_post_site(void);

#pragma mark - the stand-ins of the keyboard's views

static unsigned frame_calls, layout_calls;
static int done;          /* the steps of the main queue ran */

/* A view of the test: a frame, bounds that follow the frame, the views below, the view above and the window. */
@interface PongProbeView : NSObject {
@protected
	CGRect _frame, _bounds;       /* the place the accessors keep: the host view's own methods write them too */
}
@property (nonatomic) CGRect frame;
@property (nonatomic) CGRect bounds;
@property (nonatomic, strong) NSArray *subviews;
@property (nonatomic, weak) PongProbeView *superview;
@property (nonatomic, weak) PongProbeView *window;
- (void)addSubview:(PongProbeView *)view;
- (void)layoutSubviews;
@end

@implementation PongProbeView

- (instancetype)init
{
	if ((self = [super init])) {
		_subviews = @[];
	}
	return self;
}

- (void)setFrame:(CGRect)frame
{
	frame_calls += 1;
	_frame = frame;
	_bounds = CGRectMake(0, 0, frame.size.width, frame.size.height);
}

- (void)addSubview:(PongProbeView *)view
{
	view.superview = self;
	view.window = self.window ? self.window : self;
	self.subviews = [self.subviews arrayByAddingObject:view];
}

- (void)layoutSubviews
{
	layout_calls += 1;
}

@end

/* the keyboard's window: setFrame: is not its own (the inherited one is wrapped) */
@interface UIRemoteKeyboardWindow : PongProbeView
@end

@implementation UIRemoteKeyboardWindow
@end

/* the host of the keyboard's views: setFrame: and layoutSubviews are its own (they are wrapped in place) */
@interface UIInputSetHostView : PongProbeView
@end

@implementation UIInputSetHostView

- (void)setFrame:(CGRect)frame
{
	frame_calls += 1;
	_frame = frame;
	_bounds = CGRectMake(0, 0, frame.size.width, frame.size.height);
}

- (void)layoutSubviews
{
	layout_calls += 1;
}

@end

#pragma mark - the stand-ins of the keyboard's layout (InputUI's side)

@interface UIKBScreenTraits : NSObject
@property (nonatomic) CGRect bounds;
@property (nonatomic) double keyboardWidth;
@property (nonatomic) long long idiom, orientation;
@property (nonatomic) BOOL isSplit, isFloating, isLinear;
@property (nonatomic, weak) PongProbeView *screen;
- (instancetype)initWithScreen:(PongProbeView *)screen orientation:(long long)orientation allowFloating:(BOOL)floating
    ignoreRemoteKeyboard:(BOOL)ignore;
@end

@implementation UIKBScreenTraits
- (instancetype)initWithScreen:(PongProbeView *)screen orientation:(long long)orientation allowFloating:(BOOL)floating
    ignoreRemoteKeyboard:(BOOL)ignore
{
	if ((self = [super init])) {
		self.screen = screen;
		self.bounds = screen ? screen.bounds : CGRectMake(0, 0, 0, 0);
		self.keyboardWidth = screen ? screen.bounds.size.width : 0;
		self.idiom = 0;
		self.orientation = orientation;
		self.isFloating = floating;
		self.isLinear = YES;
	}
	return self;
}
@end

/* an input mode as TextInput gives one: it names itself */
@interface PongTestInputMode : NSObject
@property (nonatomic, strong) NSString *identifier;
@end

@implementation PongTestInputMode
@end

@interface UIKBKeyplaneChangeContext : NSObject
@property (nonatomic) CGSize size;
@property (nonatomic) BOOL sizeDidChange, selfSizingChanged;
@end

@implementation UIKBKeyplaneChangeContext
@end

@interface TUIKeyplane : NSObject
@property (nonatomic, strong) NSString *name;
@end

@implementation TUIKeyplane
@end

@interface TUIKey : PongProbeView
@property (nonatomic, strong) NSString *displayString;      /* the key is a view here, as it is in TextInput: the tracer reads its frame */
@end

@implementation TUIKey
@end

/* the controller of the keyboard's input modes (UIKit's): the library wraps the method the globe's tap comes to.
   The enabled identifiers are strings, as UIKit gives them; the modes are objects that name themselves */
@interface UIKeyboardInputModeController : NSObject
@property (nonatomic, strong) PongTestInputMode *currentInputMode, *lastUsedInputMode, *nextInputModeToUse;
@property (nonatomic, strong) NSArray *enabledInputModeIdentifiers, *activeInputModes, *activeUserSelectableInputModeIdentifiers;
- (id)nextInputModeInPreferenceListForTraits:(id)traits updatePreference:(BOOL)update skipEmoji:(signed char)skip;
@end

@implementation UIKeyboardInputModeController
- (id)nextInputModeInPreferenceListForTraits:(id)traits updatePreference:(BOOL)update skipEmoji:(signed char)skip
{
	/* as UIKit does while a next mode is planned: the planned one is taken */
	return self.nextInputModeToUse;
}
@end

@interface UIKeyboardTouchInfo : NSObject
@property (nonatomic) CGPoint initialPoint;
@property (nonatomic) long long fingerID;
@end

@implementation UIKeyboardTouchInfo
@end

/* the layout star: its six methods as the library wraps them, doing what they are asked and keeping what the
   library reads */
/* the keyboard's class: its default size is the device's class (414 points wide, the iPhone the artwork names) */
@interface UIKeyboard : PongProbeView
+ (CGSize)defaultSizeForInterfaceOrientation:(long long)orientation;
@end

@implementation UIKeyboard
+ (CGSize)defaultSizeForInterfaceOrientation:(long long)orientation
{
	return CGSizeMake(414, 226);
}
@end

@interface UIKeyboardLayoutStar : PongProbeView
@property (nonatomic, strong) NSString *keyboardName, *keyplaneName;
@property (nonatomic, strong) PongProbeView *currentKeyplaneView;
@property (nonatomic, strong) TUIKey *numberKey;
@property (nonatomic) CGRect laidOut;      /* what layoutSubviews gives the star */
+ (CGSize)keyboardSizeForInputMode:(PongTestInputMode *)mode screenTraits:(UIKBScreenTraits *)traits keyboardType:(long long)type;
@end

@implementation UIKeyboardLayoutStar

- (void)layoutSubviews
{
	[super layoutSubviews];
	_frame = _laidOut;
	_bounds = CGRectMake(0, 0, _laidOut.size.width, _laidOut.size.height);
}

+ (CGSize)keyboardSizeForInputMode:(PongTestInputMode *)mode screenTraits:(UIKBScreenTraits *)traits keyboardType:(long long)type
{
	/* as UIKit measured on the phone: narrower than the screen the traits name */
	return CGSizeMake(414, 243);
}

- (void)showKeyboardWithInputMode:(id)mode renderConfig:(id)config inputTraits:(id)input screenTraits:(UIKBScreenTraits *)screen splitTraits:(id)split
{
	self.keyboardName = @"iPhone-PortraitChoco-Pinyin10-Simplified";
	self.keyplaneName = @"Pinyin10-Simplified";
}

- (void)reloadKeyboardWithInputTraits:(id)input screenTraits:(UIKBScreenTraits *)screen splitTraits:(id)split
{
}

- (void)changeToKeyplane:(TUIKeyplane *)keyplane
{
	self.keyplaneName = keyplane.name;
}

- (void)_didChangeKeyplaneWithContext:(UIKBKeyplaneChangeContext *)context
{
}

- (TUIKey *)keyHitTest:(UIKeyboardTouchInfo *)touch
{
	return NSPointInRect(touch.initialPoint, self.numberKey.frame) ? self.numberKey : nil;
}

@end

static UIRemoteKeyboardWindow *window;
static UIInputSetHostView *host;
static PongProbeView *bar, *key, *label, *plane;
static UIKeyboardLayoutStar *star;
static UIKBScreenTraits *traits;
static PongTestInputMode *pinyin;
static UIKeyboardInputModeController *controller;
static PongProbeView *glow, *keyBar;

static PongProbeView *
pong_view(Class class, double x, double y, double width, double height)
{
	PongProbeView *view = [[class alloc] init];
	view.frame = CGRectMake(x, y, width, height);
	return view;
}

/* On the main thread, a fifth of a second in: the window and the view are placed, and the view is laid out with two
   views below it, then again (one report for each is expected a quarter of a second later).  The star of the keyboard
   is under the view: it is shown with the traits of a screen 480 by 1066.667 points, laid out at the bottom of the
   view, a touch at its "123" key is hit-tested, and the star is laid out. */
static void
keyboard(void)
{
	window = (UIRemoteKeyboardWindow *)pong_view([UIRemoteKeyboardWindow class], 0, 820.6666667, 480, 246);
	host = (UIInputSetHostView *)pong_view([UIInputSetHostView class], 0, 800, 480, 266);
	bar = pong_view([PongProbeView class], 0, 0, 480, 20);
	key = pong_view([PongProbeView class], 4.5, 20, 40, 20);
	label = pong_view([PongProbeView class], 4, 4, 20, 10);
	[key addSubview:label];
	[host addSubview:bar];
	[host addSubview:key];
	[host layoutSubviews];
	[host layoutSubviews];
	[window addSubview:host];

	star = [[UIKeyboardLayoutStar alloc] init];
	star.laidOut = CGRectMake(0, 6, 480, 260);
	plane = pong_view([PongProbeView class], 0, 0, 480, 260);
	glow = pong_view([PongProbeView class], 2, 3, 100, 20);
	keyBar = pong_view([PongProbeView class], 0, 0, 480, 45);
	star.numberKey = [[TUIKey alloc] init];
	star.numberKey.displayString = @"123";
	star.numberKey.frame = CGRectMake(0, 210, 44, 44);
	[star addSubview:glow];
	[plane addSubview:keyBar];
	[plane addSubview:star.numberKey];
	star.currentKeyplaneView = plane;
	[host addSubview:star];
	/* the traits are made from the keyboard's window (480 by 246 points in this stand-in), as UIKit makes them */
	traits = [[UIKBScreenTraits alloc] initWithScreen:window orientation:1 allowFloating:NO ignoreRemoteKeyboard:NO];
	PongTestInputMode *mode = [[PongTestInputMode alloc] init];
	mode.identifier = @"zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US";
	(void)[UIKeyboardLayoutStar keyboardSizeForInputMode:mode screenTraits:traits keyboardType:0];
	/* the controller of the input modes, with the lists of v261: the English keyboard held, the Chinese one last used */
	pinyin = mode;
	PongTestInputMode *english = [[PongTestInputMode alloc] init];
	english.identifier = @"en_US@sw=QWERTY;hw=Automatic";
	PongTestInputMode *emoji = [[PongTestInputMode alloc] init];
	emoji.identifier = @"emoji@sw=Emoji";
	controller = [[UIKeyboardInputModeController alloc] init];
	controller.currentInputMode = english;
	controller.lastUsedInputMode = pinyin;
	controller.enabledInputModeIdentifiers = @[pinyin.identifier, english.identifier, emoji.identifier];
	controller.activeInputModes = @[pinyin, english, emoji];
	controller.activeUserSelectableInputModeIdentifiers = @[english.identifier, emoji.identifier];
	(void)[UIKeyboard defaultSizeForInterfaceOrientation:1];
	[star showKeyboardWithInputMode:mode renderConfig:nil inputTraits:nil screenTraits:traits splitTraits:nil];
	[star layoutSubviews];
	UIKeyboardTouchInfo *touch = [[UIKeyboardTouchInfo alloc] init];
	touch.initialPoint = CGPointMake(10, 220);
	touch.fingerID = 7;
	[star keyHitTest:touch];
}

/* On the main thread, seven tenths of a second in (after the first report): one view is moved and the view is laid
   out twice (one report is expected); half a second after that the keyboard changes its keyplane (with and without a
   context), is hit-tested with another finger on the same key and on no key, and is laid out twice with nothing
   changed in its views; a quarter of a second after that the host view is laid out twice with nothing changed. */
static void
moved(void)
{
	key.frame = CGRectMake(10, 20, 40, 20);
	[host layoutSubviews];
	[host layoutSubviews];
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 500 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		TUIKeyplane *numbers = [[TUIKeyplane alloc] init];
		numbers.name = @"Number-Simplified";
		[star changeToKeyplane:numbers];
		UIKBKeyplaneChangeContext *context = [[UIKBKeyplaneChangeContext alloc] init];
		context.size = CGSizeMake(480, 216);
		context.sizeDidChange = YES;
		[star _didChangeKeyplaneWithContext:context];
		/* the globe: the controller is asked for the next input mode (the Chinese one is planned) */
		controller.nextInputModeToUse = pinyin;
		(void)[controller nextInputModeInPreferenceListForTraits:traits updatePreference:NO skipEmoji:1];
		UIKeyboardTouchInfo *second = [[UIKeyboardTouchInfo alloc] init];
		second.initialPoint = CGPointMake(10, 220);
		second.fingerID = 9;
		[star keyHitTest:second];
		second.initialPoint = CGPointMake(300, 5);
		[star keyHitTest:second];
		[star layoutSubviews];
		[star layoutSubviews];
		dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 400 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
			[host layoutSubviews];
			[host layoutSubviews];
			dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 400 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
				done = 1;
			});
		});
	});
}

#pragma mark - the guard exceptions of mach ports

/* iOS delivers an exception (EXC_GUARD) when a process names a port it has no right to any more, and ends the
   process for it; this Mac does not by default.  The test asks for the same exceptions, so that the library is held
   to the rule the phone holds it to: the sampler of v262 named such a port at the letting go of a watch.  The
   listener ends the program with status 77 when one comes. */
static mach_port_t guard_port;

static void *
guard_listener(void *unused)
{
	(void)unused;
	pthread_setname_np("pong.guard");
	struct { mach_msg_header_t header; uint8_t rest[256]; } message;
	for (;;) {
		message.header.msgh_size = sizeof message;
		if (mach_msg(&message.header, MACH_RCV_MSG, 0, sizeof message, guard_port, 0, 0) != KERN_SUCCESS) {
			continue;
		}
		/* after the header (24), the count of the descriptors (4), the thread and the task (2 x 12) and the NDR
		 * record (8): the exception (8 bytes here, its low 4 the type) and its two codes (8 each) */
		int64_t exception = 0;
		uint64_t code = 0, subcode = 0;
		memcpy(&exception, message.rest + 36, 8);
		memcpy(&code, message.rest + 44, 8);
		memcpy(&subcode, message.rest + 52, 8);
		printf("a mach port guard exception came to the test's listener: exception=%u code=0x%llx subcode=0x%llx "
		    "(the library named a port it had no right to)\n", (unsigned)(exception & 0xffffffffu), (unsigned long long)code, (unsigned long long)subcode);
		fflush(stdout);
		_exit(77);
	}
	return NULL;
}

static void
ask_for_guards(void)
{
	if (mach_port_allocate(mach_task_self(), MACH_PORT_RIGHT_RECEIVE, &guard_port) != KERN_SUCCESS ||
	    mach_port_insert_right(mach_task_self(), guard_port, guard_port, MACH_MSG_TYPE_MAKE_SEND) != KERN_SUCCESS) {
		fprintf(stderr, "the port of the guard exceptions could not be made\n");
		exit(4);
	}
	pthread_t listener;
	if (pthread_create(&listener, NULL, guard_listener, NULL) != 0) {
		fprintf(stderr, "the listener of the guard exceptions could not be made\n");
		exit(4);
	}
	(void)pthread_detach(listener);
	if (task_set_exc_guard_behavior(mach_task_self(), TASK_EXC_GUARD_MP_DELIVER) != KERN_SUCCESS) {
		fprintf(stderr, "the program could not ask for mach port guard exceptions\n");
		exit(4);
	}
}

/* Every thread of the program takes the listener as its exception port for guards: the library's sampler thread
   was made before main ran, and the test of the race runs on it. */
static void
route_guards(void)
{
	thread_act_array_t list = NULL;
	mach_msg_type_number_t count = 0;
	if (task_threads(mach_task_self(), &list, &count) != KERN_SUCCESS) {
		fprintf(stderr, "the threads of the program could not be listed\n");
		exit(4);
	}
	unsigned routed = 0;
	for (mach_msg_type_number_t i = 0; i < count; ++i) {
		if (thread_set_exception_ports(list[i], EXC_MASK_GUARD, guard_port, EXCEPTION_DEFAULT | MACH_EXCEPTION_CODES, 0) == KERN_SUCCESS) {
			routed++;
		}
		(void)mach_port_deallocate(mach_task_self(), list[i]);
	}
	vm_deallocate(mach_task_self(), (vm_address_t)list, count * sizeof(list[0]));
	if (!routed) {
		fprintf(stderr, "no thread took the listener of the guard exceptions\n");
		exit(4);
	}
}

#pragma mark - the threads

static long long
milliseconds(void)
{
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	return (long long)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

void
pong_burn_leaf(volatile unsigned *counter)
{
	for (unsigned i = 0; i < 24000000; ++i) {
		*counter = *counter + 1;
	}
}

void
pong_burn_three(volatile unsigned *counter)
{
	pong_burn_leaf(counter);
}

void
pong_burn_one(volatile unsigned *counter)
{
	pong_burn_three(counter);
}

void
pong_post_site(void)
{
	[[NSNotificationCenter defaultCenter] postNotificationName:@"pong.storm" object:nil userInfo:nil];
}

struct burn {
	volatile unsigned counter;
	long long until;
};

static void *
burner(void *argument)
{
	struct burn *burn = argument;
	pthread_setname_np("pong.burn");
	while (milliseconds() < burn->until) {
		pong_burn_one(&burn->counter);
	}
	/* the main thread is in the main queue: the program ends here */
	printf("the burning thread added %u; the stand-ins of the keyboard were asked setFrame: %u times and layoutSubviews %u times\n",
	    burn->counter, frame_calls, layout_calls);
	fflush(stdout);
	exit(done ? 0 : 3);
	return NULL;
}

static void *
poster(void *argument)
{
	struct burn *burn = argument;
	pthread_setname_np("pong.poster");
	while (milliseconds() < burn->until) {
		pong_post_site();
		usleep(2000);
	}
	return NULL;
}

static void *
fleeting(void *argument)
{
	(void)argument;
	usleep(30000);
	return NULL;
}

static void *
spawner(void *argument)
{
	struct burn *burn = argument;
	while (milliseconds() < burn->until) {
		pthread_t other;
		if (pthread_create(&other, NULL, fleeting, NULL) == 0) {
			pthread_detach(other);
		}
		usleep(100000);
	}
	return NULL;
}

int
main(void)
{
	static struct burn burn;
	burn.counter = 0;
	burn.until = milliseconds() + BURN_MS;
	ask_for_guards();

	pthread_t thread[3];
	if (pthread_create(&thread[0], NULL, burner, &burn) != 0 ||
	    pthread_create(&thread[1], NULL, poster, &burn) != 0 ||
	    pthread_create(&thread[2], NULL, spawner, &burn) != 0) {
		fprintf(stderr, "a thread could not be made\n");
		return 1;
	}
	route_guards();
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 200 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		keyboard();
	});
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 700 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		moved();
	});
	dispatch_main();
	return 0;
}
