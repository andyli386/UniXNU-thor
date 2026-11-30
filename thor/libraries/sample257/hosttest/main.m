/* Host test of the library of v257 (this Mac).  A thread named pong.burn runs a chain of three calls down to a loop
   for thirteen seconds; another thread posts the notification pong.storm as fast as it can from pong_post_site
   meanwhile; short-lived threads come and go; the main thread runs the main queue, as an application's does.

   The library wraps four methods of the keyboard's views and reads the views a quarter of a second after UIKit's last
   change: the stand-ins here are a window (UIRemoteKeyboardWindow, which does not define setFrame: itself: the
   inherited one is wrapped) and a host view (UIInputSetHostView, with its own setFrame: and layoutSubviews; there is
   no UIKeyboardViewControllerView, so three of the four methods are wrapped).  On the main queue the window and the
   view are placed, the view is laid out twice with two views below it (one of them with a view of its own); half a
   second later one of them is moved and the view laid out twice again; then the view is laid out twice with nothing
   changed.  run.sh reads what the library reports and compares it with these rectangles.  The functions are external
   so that dladdr of this Mac names them. */
#import <CoreGraphics/CoreGraphics.h>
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

#pragma mark - the stand-ins of the keyboard's views

static unsigned frame_calls, layout_calls;
static int done;          /* the steps of the main queue ran */

/* A view of the test: a frame, bounds that follow the frame, and the views below. */
@interface PongProbeView : NSObject {
@protected
	CGRect _frame, _bounds;       /* the place the accessors keep: the host view's own methods write them too */
}
@property (nonatomic) CGRect frame;
@property (nonatomic) CGRect bounds;
@property (nonatomic, strong) NSArray *subviews;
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

static UIRemoteKeyboardWindow *window;
static UIInputSetHostView *host;
static PongProbeView *bar, *key, *label;

static PongProbeView *
pong_view(Class class, double x, double y, double width, double height)
{
	PongProbeView *view = [[class alloc] init];
	view.frame = CGRectMake(x, y, width, height);
	return view;
}

/* On the main thread, a fifth of a second in: the window and the view are placed, and the view is laid out with two
   views below it, then again (one report for each is expected a quarter of a second later). */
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
}

/* On the main thread, seven tenths of a second in (after the first report): one view is moved and the view is laid
   out twice (one report is expected); half a second after that the view is laid out twice with nothing changed (no
   report is expected). */
static void
moved(void)
{
	key.frame = CGRectMake(10, 20, 40, 20);
	[host layoutSubviews];
	[host layoutSubviews];
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 500 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		[host layoutSubviews];
		[host layoutSubviews];
		dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 400 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
			done = 1;
		});
	});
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

	pthread_t thread[3];
	if (pthread_create(&thread[0], NULL, burner, &burn) != 0 ||
	    pthread_create(&thread[1], NULL, poster, &burn) != 0 ||
	    pthread_create(&thread[2], NULL, spawner, &burn) != 0) {
		fprintf(stderr, "a thread could not be made\n");
		return 1;
	}
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 200 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		keyboard();
	});
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 700 * NSEC_PER_MSEC), dispatch_get_main_queue(), ^(void) {
		moved();
	});
	dispatch_main();
	return 0;
}
