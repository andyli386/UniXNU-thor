/* Host test of the library (this Mac; written for v254, re-timed for v256).  A thread named pong.burn runs a chain of
   three calls down to a loop for thirteen seconds; another thread posts the notification pong.storm as fast as it can from pong_post_site
   meanwhile; short-lived threads come and go; the main thread runs the main queue, as an application's does.

   The library reads the place of the keyboard through classes named UIApplication and UIScreen with windows and
   views: here they are stand-ins of the test with rectangles of their own (a window is 480 by 1066.667 points,
   the keyboard's window sits at the bottom, its keyboard view four and a half points to the right; after two
   seconds the view is moved to the left edge, after two more the window goes away).  run.sh reads what the library
   reports and compares it with these rectangles and with the storm.  The functions are external so that dladdr of
   this Mac names them. */
#import <Foundation/Foundation.h>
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

#pragma mark - the stand-ins of the views

typedef struct { double top, left, bottom, right; } PongEdgeInsets;
typedef struct { double x, y; } PongPoint;
typedef struct { double width, height; } PongSize;
typedef struct { PongPoint origin; PongSize size; } PongRect;

/* A view: a frame in its superview, its bounds, the views below, and rectangles carried up to a window. */
@interface PongView : NSObject
@property (nonatomic) PongRect frame;
@property (nonatomic) PongRect bounds;
@property (nonatomic, strong) NSArray *subviews;
@property (nonatomic, weak) PongView *superview;
@property (nonatomic) PongEdgeInsets safeAreaInsets;
@property (nonatomic, getter=isHidden) BOOL hidden;
- (void)addSubview:(PongView *)view;
- (PongRect)convertRect:(PongRect)rect toView:(PongView *)view;
@end

@implementation PongView
- (instancetype)init
{
	if ((self = [super init])) {
		_subviews = @[];
	}
	return self;
}

- (void)addSubview:(PongView *)view
{
	view.superview = self;
	self.subviews = [self.subviews arrayByAddingObject:view];
}

- (PongRect)convertRect:(PongRect)rect toView:(PongView *)view
{
	PongPoint origin = rect.origin;
	PongView *node = self;
	while (node && node != view && node.superview) {
		origin.x += node.frame.origin.x;
		origin.y += node.frame.origin.y;
		node = node.superview;
	}
	return (PongRect){origin, rect.size};
}
@end

@interface PongViewController : NSObject
@property (nonatomic, strong) PongView *view;
@end
@implementation PongViewController
@end

@interface PongWindow : PongView
@property (nonatomic) double windowLevel;
@property (nonatomic, strong) PongViewController *rootViewController;
@end
@implementation PongWindow
@end

@interface PongAppWindow : PongWindow
@end
@implementation PongAppWindow
@end

/* the name the library looks for: a window "of the keyboard" */
@interface UIRemoteKeyboardWindow : PongWindow
@end
@implementation UIRemoteKeyboardWindow
@end

@interface PongHostRoot : PongView
@end
@implementation PongHostRoot
@end

@interface PongKeyboardView : PongView
@end
@implementation PongKeyboardView
@end

@interface PongCandidateBar : PongView
@end
@implementation PongCandidateBar
@end

@interface PongKey : PongView
@end
@implementation PongKey
@end

@interface UIScreen : NSObject
@property (nonatomic) PongRect bounds;
@property (nonatomic) PongRect nativeBounds;
@property (nonatomic) double scale;
@property (nonatomic) double nativeScale;
@property (nonatomic) PongEdgeInsets safeAreaInsets;
+ (instancetype)mainScreen;
@end

static UIScreen *pong_screen;

@implementation UIScreen
+ (instancetype)mainScreen
{
	return pong_screen;
}
@end

@interface UIApplication : NSObject
@property (nonatomic, strong) NSArray *windows;
+ (instancetype)sharedApplication;
@end

static UIApplication *pong_application;

@implementation UIApplication
+ (instancetype)sharedApplication
{
	return pong_application;
}
@end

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

static PongRect
pong_rect(double x, double y, double width, double height)
{
	return (PongRect){{x, y}, {width, height}};
}

static PongView *
pong_view(Class class, double x, double y, double width, double height)
{
	PongView *view = [[class alloc] init];
	view.frame = pong_rect(x, y, width, height);
	view.bounds = pong_rect(0, 0, width, height);
	return view;
}

static PongWindow *pong_keyboard, *pong_app_window;
static PongView *pong_keys, *pong_key;

/* On the main thread, five seconds in: the keyboard's window with its views (the library's first look at the keyboard
   waits for the sixth second). */
static void
pong_keyboard_up(void *unused)
{
	(void)unused;

	pong_keyboard = (PongWindow *)pong_view([UIRemoteKeyboardWindow class], 0, 820.6666667, 480, 246);
	pong_keyboard.windowLevel = 1000000;
	PongViewController *controller = [[PongViewController alloc] init];
	controller.view = pong_view([PongHostRoot class], 0, 0, 480, 246);
	pong_keyboard.rootViewController = controller;
	pong_keys = pong_view([PongKeyboardView class], 4.5, 0, 475.5, 246);
	pong_key = pong_view([PongKey class], 10, 226, 40, 20);
	[pong_keys addSubview:pong_key];
	[controller.view addSubview:pong_view([PongCandidateBar class], 0, -20, 480, 20)];
	[controller.view addSubview:pong_keys];
	for (unsigned i = 0; i < 20; ++i) {
		[controller.view addSubview:pong_view([PongView class], i, 0, 1, 1)];
	}
	pong_application.windows = [pong_application.windows arrayByAddingObject:pong_keyboard];
}

/* On the main thread, seven seconds in: the keyboard view stands at the left edge. */
static void
pong_keyboard_moved(void *unused)
{
	(void)unused;

	pong_keys.frame = pong_rect(0, 0, 480, 246);
}

/* On the main thread, nine seconds in: the keyboard's window goes away. */
static void
pong_keyboard_down(void *unused)
{
	(void)unused;
	pong_application.windows = @[pong_app_window];
	pong_keyboard = nil;
	pong_keys = pong_key = nil;
}

static void *
burner(void *argument)
{
	struct burn *burn = argument;
	pthread_setname_np("pong.burn");
	while (milliseconds() < burn->until) {
		pong_burn_one(&burn->counter);
	}
	/* the main thread is in the main queue: the program ends here */
	printf("the burning thread added %u\n", burn->counter);
	fflush(stdout);
	exit(0);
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

static void *
director(void *argument)
{
	const long long start = milliseconds();
	(void)argument;
	void (*steps[3])(void *) = { pong_keyboard_up, pong_keyboard_moved, pong_keyboard_down };
	const long long at[3] = { 5000, 7000, 9000 };
	for (unsigned i = 0; i < 3; ++i) {
		while (milliseconds() < start + at[i]) {
			usleep(10000);
		}
		dispatch_sync_f(dispatch_get_main_queue(), NULL, steps[i]);
	}
	return NULL;
}

int
main(void)
{
	static struct burn burn;
	burn.counter = 0;
	burn.until = milliseconds() + BURN_MS;

	pong_screen = [[UIScreen alloc] init];
	pong_screen.bounds = pong_rect(0, 0, 480, 1066.6666667);
	pong_screen.nativeBounds = pong_rect(0, 0, 1440, 3200);
	pong_screen.scale = pong_screen.nativeScale = 3;
	pong_application = [[UIApplication alloc] init];
	pong_app_window = (PongWindow *)pong_view([PongAppWindow class], 0, 0, 480, 1066.6666667);
	pong_app_window.windowLevel = 0;
	pong_application.windows = @[pong_app_window];

	pthread_t thread[4];
	if (pthread_create(&thread[0], NULL, burner, &burn) != 0 ||
	    pthread_create(&thread[1], NULL, poster, &burn) != 0 ||
	    pthread_create(&thread[2], NULL, spawner, &burn) != 0 ||
	    pthread_create(&thread[3], NULL, director, &burn) != 0) {
		fprintf(stderr, "a thread could not be made\n");
		return 1;
	}
	dispatch_main();
	return 0;
}
