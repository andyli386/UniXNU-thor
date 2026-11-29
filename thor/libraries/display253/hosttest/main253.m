/* Host test of the display library (this Mac, process name backboardd).
   -[CADisplay bounds]: QuartzCore's CADisplay class of this Mac carries the hook; the objects asked are
   instances without QuartzCore's own state, so the subclass answers every getter the library calls.  The
   stand-in reports the identity's size and the panel's native bounds (the hook answers the panel's size); a
   second subclass reports other native bounds (the hook keeps the size).
   The canvas: the library's three calls on cfprefsd are given a dictionary of this test (so the Mac's own
   preferences are not touched); PONG_DISPLAY_TEST_HAVE says what the domain held and PONG_DISPLAY_TEST_CANVAS
   what the kernel named; the dictionary must then hold PONG_DISPLAY_TEST_EXPECT (a size or none).
   The window server: QuartzCore of this Mac has CAWindowServer and CAWindowServerDisplay.  The wrappers'
   originals are replaced so that nothing of a real window server runs; the answer is an array holding one
   stand-in display (QuartzCore's -bounds, which the library hooks; the original is the test's), and what is
   reported of it is compared in run.sh. */
#import <Foundation/Foundation.h>
#import <QuartzCore/QuartzCore.h>
#import <dlfcn.h>
#import <objc/message.h>
#import <objc/runtime.h>

@interface CADisplay : NSObject
- (CGRect)bounds;
- (CGRect)nativeBounds;
@end
@interface CAWindowServerDisplay : NSObject
@end

@interface PongStandIn : CADisplay
@property (nonatomic) CGRect panel;
@end
@implementation PongStandIn
- (CGRect)nativeBounds { return self.panel; }
- (double)scale { return 3; }
- (double)nativeScale { return 3; }
- (double)pointScale { return 3; }
- (id)currentMode { return nil; }
@end

@interface PongWindowDisplay : CAWindowServerDisplay
@end
@implementation PongWindowDisplay
/* -bounds is not overridden here: QuartzCore's (the library's hook runs, and the original it calls is the test's) */
- (CGRect)nativeBounds { return CGRectMake(0, 0, 1440, 3200); }
- (CGSize)nativeSize { return CGSizeMake(1440, 3200); }
- (double)scale { return 3; }
- (CGSize)scales { return CGSizeMake(3, 3); }
@end

struct pong_rect { double x, y, width, height; };

static struct pong_rect stand_in_bounds(id self, SEL selector)
{
	(void)self; (void)selector;
	struct pong_rect rect = {0, 0, 1206, 2622};
	return rect;
}

static struct pong_rect window_display_bounds(id self, SEL selector)
{
	(void)self; (void)selector;
	struct pong_rect rect = {0, 0, 1206, 2622};
	return rect;
}

static id window_server_answer(id self, SEL selector, unsigned display_id)
{
	(void)self; (void)selector; (void)display_id;
	id display = class_createInstance(objc_lookUpClass("PongWindowDisplay"), 0);
	return [NSArray arrayWithObject:display];
}

/* The store of the test: what cfprefsd would hold for the domain. */
static NSMutableDictionary<NSString *, NSNumber *> *store;
static unsigned syncs;

typedef CFTypeRef (*canvas_get_fn)(CFStringRef key, CFStringRef domain);
typedef void (*canvas_set_fn)(CFStringRef key, CFTypeRef value, CFStringRef domain);
typedef Boolean (*canvas_sync_fn)(CFStringRef domain);

static CFTypeRef store_get(CFStringRef key, CFStringRef domain)
{
	(void)domain;
	return (__bridge_retained CFTypeRef)[store objectForKey:(__bridge NSString *)key];
}

static void store_set(CFStringRef key, CFTypeRef value, CFStringRef domain)
{
	(void)domain;
	if (value) {
		if (CFGetTypeID(value) != CFNumberGetTypeID()) { printf("FAIL: the library stores something that is not a number\n"); exit(3); }
		[store setObject:(__bridge NSNumber *)value forKey:(__bridge NSString *)key];
	} else {
		[store removeObjectForKey:(__bridge NSString *)key];
	}
}

static Boolean store_sync(CFStringRef domain)
{
	(void)domain;
	syncs++;
	return true;
}

static int64_t key(NSString *name)
{
	NSNumber *number = [store objectForKey:name];
	return number ? number.longLongValue : -1;
}

static void show(const char *what, CGRect rect)
{
	printf("%s: %.0fx%.0f\n", what, rect.size.width, rect.size.height);
}

static NSString *environment(NSString *name)
{
	return [[[NSProcessInfo processInfo] environment] objectForKey:name];
}

int main(void)
{
	@autoreleasepool {
		typedef void (*pong_test_origin_t)(struct pong_rect (*origin)(id, SEL));
		typedef void (*pong_window_origin_t)(struct pong_rect (*origin)(id, SEL));
		typedef void (*pong_server_origin_t)(id (*origin)(id, SEL, uint32_t));
		typedef void (*pong_store_t)(canvas_get_fn get, canvas_set_fn set, canvas_sync_fn sync);
		pong_test_origin_t put = (pong_test_origin_t)dlsym(RTLD_DEFAULT, "pong_display_test_origin");
		pong_store_t give = (pong_store_t)dlsym(RTLD_DEFAULT, "pong_display_test_store");
		if (!put || !give) { printf("the library is not loaded\n"); return 1; }
		if (strcmp(getprogname(), "backboardd")) {
			printf("Other: -bounds is still QuartzCore's own %p\n",
			    method_getImplementation(class_getInstanceMethod(objc_lookUpClass("CADisplay"), sel_registerName("bounds"))));
			return 0;
		}
		/* the canvas: the domain held what PONG_DISPLAY_TEST_HAVE says; the library does what PONG_DISPLAY_TEST_CANVAS names */
		store = [NSMutableDictionary dictionary];
		NSString *have = environment(@"PONG_DISPLAY_TEST_HAVE");
		if (have.length) {
			NSArray *parts = [have componentsSeparatedByString:@"x"];
			store[@"canvas_width"] = @([parts[0] longLongValue]);
			store[@"canvas_height"] = @([parts[1] longLongValue]);
		}
		unsigned before = syncs;
		give(store_get, store_set, store_sync);
		int64_t width = key(@"canvas_width"), height = key(@"canvas_height");
		NSString *got = height < 0 ? @"none" : [NSString stringWithFormat:@"%lldx%lld", (long long)width, (long long)height];
		NSString *expect = environment(@"PONG_DISPLAY_TEST_EXPECT");
		printf("canvas: %s in %u synchronize\n", got.UTF8String, syncs - before);
		if (expect && ![expect isEqualToString:got]) {
			printf("FAIL: the canvas is %s, expected %s\n", got.UTF8String, expect.UTF8String);
			return 2;
		}
		/* -[CADisplay bounds] */
		put(stand_in_bounds);
		PongStandIn *on_panel = class_createInstance(objc_lookUpClass("PongStandIn"), 0);
		on_panel.panel = CGRectMake(0, 0, 1440, 3200);
		show("stand-in on the panel, call 1", [on_panel bounds]);
		show("stand-in on the panel, call 2", [on_panel bounds]);
		PongStandIn *elsewhere = class_createInstance(objc_lookUpClass("PongStandIn"), 0);
		elsewhere.panel = CGRectMake(0, 0, 1920, 1080);
		show("the same size on other native bounds", [elsewhere bounds]);
		PongStandIn *no_size = class_createInstance(objc_lookUpClass("PongStandIn"), 0);
		show("the identity's size while the display has no size of its own", [no_size bounds]);
		/* the window server's display: stand-ins answer what the wrappers ask */
		if (objc_lookUpClass("CAWindowServer") && objc_lookUpClass("CAWindowServerDisplay")) {
			pong_window_origin_t put_window = (pong_window_origin_t)dlsym(RTLD_DEFAULT, "pong_display_test_window_origin");
			pong_server_origin_t put_server = (pong_server_origin_t)dlsym(RTLD_DEFAULT, "pong_display_test_server_origin");
			if (!put_window || !put_server) { printf("the wrappers are not loaded\n"); return 1; }
			put_window(window_display_bounds);
			put_server(window_server_answer);
			id server = class_createInstance(objc_lookUpClass("CAWindowServer"), 0);
			id answer = ((id(*)(id, SEL, unsigned))objc_msgSend)(server, sel_registerName("displayWithDisplayId:"), 1u);
			id first = ((id(*)(id, SEL, unsigned))objc_msgSend)(answer, sel_registerName("objectAtIndex:"), 0u);
			show("the window server's display, call 1", [first bounds]);
			show("the window server's display, call 2", [first bounds]);
		}
	}
	return 0;
}
