/* SPDX-License-Identifier: MIT */
/* Pong display v253: the render server (backboardd) draws the panel's own size again.
 *
 * What the log kit of v252 showed (2026-11-29).  On the data partition lies
 * /var/mobile/Library/Preferences/com.apple.iokit.IOMobileGraphicsFamily.plist with canvas_width = 1206 and
 * canvas_height = 2622.  The same file, to the byte (sha256 29850c2f...), is in the kits of v249, v250, v251 and
 * v252, written once, 2785 s into some boot before v249.  IOMobileFramebuffer (22H374) reads these two keys of that
 * domain when a process opens the framebuffer (IOMobileFramebufferOpen: CFPreferencesCopyAppValue; without them it takes
 * the properties canvas-width and canvas-height of the service) and keeps them as the size of its canvas: the mode
 * the render server is given (-[CAWindowServerDisplay bounds] reads it, and "StartWindowServer: initial main screen
 * size:{1206, 2622} scale:3" is what backboardd logs of it).  The panel driver of the kernel reports the panel itself
 * (1440x3200) as its display size, so every frame was drawn at 1206x2622 and enlarged by the kernel with the bilinear
 * filter: the text is resampled (the user's "字体毛刺 ... 没有原生的好看") and the kernel spent about 17 ms of processor
 * time a frame on the enlargement (THOR LOAD: kernel_task 775 ms in a second with touches).
 *
 * v237 to v239 drew the panel's size: that was before the file existed.  v245 and v246 took {1206, 2622} for a
 * stand-in of a display without information and hooked -[CADisplay bounds]; the window server does not take its size
 * from there (it asks the display object of -[CAWindowServer displayWithDisplayId:]), which is why nothing changed.
 *
 * What this library does.  The kernel puts it into backboardd (which runs as mobile, the user of that file) and
 * stages a file of four bytes, /private/var/pong/thor-display-canvas, with the value of /chosen thor-display-canvas:
 * 0 or nothing is the panel's own size, any other number is a height to draw at.  Its constructor, long before the
 * window server opens the framebuffer (backboardd starts at 31 s, the framebuffer is opened at 50 s), makes the two
 * keys say that through CFPreferences itself, so cfprefsd's copy and the file agree: with the panel's size the keys
 * are removed, with a height they are set to it and the matching width.  What was there and what is there now is
 * reported.  -[CADisplay bounds] is watched as before (v246's hook is kept: it answers the panel's size for the
 * identity's, nothing else), and the display the window server is given is reported once (bounds, native size,
 * scale) so that the log says whether the canvas took.
 *
 * Needs libSystem, libobjc and CoreFoundation, as backboardd itself does.  Host test: hosttest/run.sh (compiled with
 * PONG_DISPLAY_HOSTTEST: the lines go to a file, the canvas height comes from PONG_DISPLAY_TEST_CANVAS, and the
 * three calls on cfprefsd go to a dictionary of the test, so that the Mac's own preferences are not touched; the
 * real calls were tried once by hand on the Mac on 2026-11-29: set to 1206x2622, then removed, each "written").
 */
#include <CoreFoundation/CoreFoundation.h>
#include <fcntl.h>
#include <mach-o/dyld.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <unistd.h>

struct pong_rect {
	double x, y, width, height;
};
struct pong_size {
	double width, height;
};

#define IDENTITY_WIDTH 1206.0
#define IDENTITY_HEIGHT 2622.0
#define PANEL_WIDTH 1440.0
#define PANEL_HEIGHT 3200.0
#define FIRST_CALLS 8            /* every one of the first calls is reported */
#define POWER_REPORTS_UNTIL 2048 /* then at every power of two up to this call number */
#define CANVAS_FILE "/private/var/pong/thor-display-canvas"   /* four bytes: what /chosen thor-display-canvas says */

#ifdef PONG_DISPLAY_HOSTTEST
#define CANVAS_DOMAIN CFSTR("pong.display.hosttest")
static const char *test_file;    /* the Mac comparison test collects the lines in a file */
#else
#define CANVAS_DOMAIN CFSTR("com.apple.iokit.IOMobileGraphicsFamily")
#endif

static struct pong_rect (*original_bounds)(id, SEL);
static bool native_allowed;
static unsigned calls;
static __thread bool inside;     /* nothing of this library calls into the display again from inside */

static void
report(const char *text)
{
#ifdef PONG_DISPLAY_HOSTTEST
	if (test_file) {
		int fd = open(test_file, O_WRONLY | O_APPEND | O_CREAT, 0644);
		if (fd >= 0) {
			ssize_t ignored = write(fd, text, strlen(text));
			ignored = write(fd, "\n", 1);
			(void)ignored;
			close(fd);
		}
		return;
	}
#endif
	(void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, (void *)text, strlen(text) + 1);
}

static void
report_line(const char *format, ...)
__attribute__((format(printf, 1, 2)));

static void
report_line(const char *format, ...)
{
	char line[700];
	va_list arguments;
	va_start(arguments, format);
	int length = vsnprintf(line, sizeof line, format, arguments);
	va_end(arguments);
	if (length > 0 && (size_t)length < sizeof line) {
		report(line);
	}
}

static bool
responds(id object, const char *name)
{
	return object && ((bool(*)(id, SEL, SEL))objc_msgSend)(object, sel_registerName("respondsToSelector:"),
	    sel_registerName(name));
}

/* The getters below are called with "inside" set, so that a getter which asked -bounds again would not
 * come back here. */
static struct pong_rect
rect_of(id object, const char *name)
{
	struct pong_rect rect = {0, 0, 0, 0};
	if (responds(object, name)) {
		rect = ((struct pong_rect(*)(id, SEL))objc_msgSend)(object, sel_registerName(name));
	}
	return rect;
}

static struct pong_size
size_of(id object, const char *name)
{
	struct pong_size size = {0, 0};
	if (responds(object, name)) {
		size = ((struct pong_size(*)(id, SEL))objc_msgSend)(object, sel_registerName(name));
	}
	return size;
}

static double
double_of(id object, const char *name)
{
	return responds(object, name) ? ((double(*)(id, SEL))objc_msgSend)(object, sel_registerName(name)) : -1.0;
}

/* ------------------------------------------------------------------ the canvas of IOMobileFramebuffer */

/* The height the render server is to draw at: what the kernel staged from /chosen thor-display-canvas (four bytes,
 * little endian); 0 when nothing is staged or the file cannot be read: the panel's own size. */
static uint32_t
canvas_height(void)
{
#ifdef PONG_DISPLAY_HOSTTEST
	const char *text = getenv("PONG_DISPLAY_TEST_CANVAS");
	return text ? (uint32_t)strtoul(text, NULL, 10) : 0;
#else
	int fd = open(CANVAS_FILE, O_RDONLY | O_CLOEXEC);
	if (fd < 0) {
		return 0;
	}
	unsigned char bytes[4] = {0};
	ssize_t got = read(fd, bytes, sizeof bytes);
	close(fd);
	if (got != (ssize_t)sizeof bytes) {
		return 0;
	}
	return (uint32_t)bytes[0] | (uint32_t)bytes[1] << 8 | (uint32_t)bytes[2] << 16 | (uint32_t)bytes[3] << 24;
#endif
}

/* The three calls on cfprefsd, through pointers so that the Mac test can give them a store of its own. */
typedef CFTypeRef (*canvas_get_fn)(CFStringRef key, CFStringRef domain);
typedef void (*canvas_set_fn)(CFStringRef key, CFTypeRef value, CFStringRef domain);
typedef Boolean (*canvas_sync_fn)(CFStringRef domain);
static canvas_get_fn canvas_get = CFPreferencesCopyAppValue;
static canvas_set_fn canvas_set = CFPreferencesSetAppValue;
static canvas_sync_fn canvas_sync = CFPreferencesAppSynchronize;

/* The number a key of the domain holds, -1 when it is not set or is not a number. */
static int64_t
canvas_key(CFStringRef key)
{
	CFNumberRef value = canvas_get(key, CANVAS_DOMAIN);
	if (!value) {
		return -1;
	}
	int64_t number = -1;
	if (CFGetTypeID(value) == CFNumberGetTypeID()) {
		(void)CFNumberGetValue(value, kCFNumberSInt64Type, &number);
	}
	CFRelease(value);
	return number;
}

/* Makes the two keys say what the kernel named: nothing (the panel's own size) or a canvas of the given height and
 * the width that goes with the identity's shape.  Reports what was there and what is there now. */
static void
set_canvas(uint32_t height)
{
	const int64_t width_before = canvas_key(CFSTR("canvas_width"));
	const int64_t height_before = canvas_key(CFSTR("canvas_height"));
	const bool wanted = height != 0;
	const int64_t height_wanted = wanted ? (int64_t)height : -1;
	/* the width of the identity for this height: 2622 gives 1206 */
	const int64_t width_wanted = wanted ?
	    (int64_t)(((uint64_t)height * (uint64_t)IDENTITY_WIDTH + (uint64_t)(IDENTITY_HEIGHT / 2)) /
	    (uint64_t)IDENTITY_HEIGHT) : -1;
	if (height_before == height_wanted && width_before == width_wanted) {
		report_line("Pong Probe: display v253: the canvas of IOMobileFramebuffer already %s",
		    wanted ? "set" : "free (the panel's own size)");
		return;
	}
	bool stored = true;
	if (wanted) {
		int32_t width = (int32_t)width_wanted, number = (int32_t)height;
		CFNumberRef width_value = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &width);
		CFNumberRef height_value = CFNumberCreate(kCFAllocatorDefault, kCFNumberSInt32Type, &number);
		if (width_value && height_value) {
			canvas_set(CFSTR("canvas_width"), width_value, CANVAS_DOMAIN);
			canvas_set(CFSTR("canvas_height"), height_value, CANVAS_DOMAIN);
		} else {
			stored = false;
		}
		if (width_value) {
			CFRelease(width_value);
		}
		if (height_value) {
			CFRelease(height_value);
		}
	} else {
		canvas_set(CFSTR("canvas_width"), NULL, CANVAS_DOMAIN);
		canvas_set(CFSTR("canvas_height"), NULL, CANVAS_DOMAIN);
	}
	if (stored) {
		stored = canvas_sync(CANVAS_DOMAIN) != false;
	}
	const int64_t width_after = canvas_key(CFSTR("canvas_width"));
	const int64_t height_after = canvas_key(CFSTR("canvas_height"));
	const char *before = height_before < 0 ? "nothing" : "a size", *after = height_after < 0 ? "nothing" : "a size";
	report_line("Pong Probe: display v253: the canvas of IOMobileFramebuffer was %s (%lldx%lld) and is now %s (%lldx%lld): "
	    "%s; /chosen thor-display-canvas = %u", before, width_before, height_before, after, width_after, height_after,
	    stored ? "written through cfprefsd" : "NOT stored", height);
}

/* ------------------------------------------------------------------ what the window server is given */

static id (*original_display_with)(id, SEL, uint32_t);
static struct pong_rect (*original_display_bounds)(id, SEL);
static unsigned display_with_calls, display_bounds_calls;

/* Only getters are called.  The first display of the answer is described. */
static void
describe_window_display(id answer, uint32_t display_id, unsigned number)
{
	if (!answer) {
		report_line("Pong Probe: display v253: call %u of -[CAWindowServer displayWithDisplayId:] (%u) answered nil",
		    number, display_id);
		return;
	}
	id display = answer;
	if (responds(answer, "count")) {
		unsigned count = ((unsigned(*)(id, SEL))objc_msgSend)(answer, sel_registerName("count"));
		display = count ? ((id(*)(id, SEL, unsigned))objc_msgSend)(answer, sel_registerName("objectAtIndex:"), 0) : nil;
		report_line("Pong Probe: display v253: call %u of -[CAWindowServer displayWithDisplayId:] (%u) answered %s of %u",
		    number, display_id, class_getName(object_getClass(answer)), count);
	}
	if (!display) {
		return;
	}
	struct pong_rect bounds = rect_of(display, "bounds"), native = rect_of(display, "nativeBounds");
	struct pong_size native_size = size_of(display, "nativeSize"), scales = size_of(display, "scales");
	report_line("Pong Probe: display v253: the window server's display is %s %p: bounds %.0fx%.0f at %.0f,%.0f; "
	    "nativeBounds %.0fx%.0f; nativeSize %.0fx%.0f; scale %g; scales %.0f,%.0f",
	    class_getName(object_getClass(display)), display, bounds.width, bounds.height, bounds.x, bounds.y,
	    native.width, native.height, native_size.width, native_size.height, double_of(display, "scale"),
	    scales.width, scales.height);
}

static id
pong_display_with(id self, SEL selector, uint32_t display_id)
{
	id answer = original_display_with(self, selector, display_id);
	if (!inside) {
		inside = true;
		unsigned number = __atomic_add_fetch(&display_with_calls, 1U, __ATOMIC_RELAXED);   /* the first call is 1 */
		if (number <= 3) {
			describe_window_display(answer, display_id, number);
		}
		inside = false;
	}
	return answer;
}

static struct pong_rect
pong_display_bounds(id self, SEL selector)
{
	struct pong_rect bounds = original_display_bounds(self, selector);
	if (!inside) {
		inside = true;
		unsigned number = __atomic_add_fetch(&display_bounds_calls, 1U, __ATOMIC_RELAXED);
		if (number <= 4 || (number <= 4096 && (number & (number - 1)) == 0)) {
			struct pong_size native_size = size_of(self, "nativeSize");
			report_line("Pong Probe: display v253: call %u of -bounds on %s %p: %.0fx%.0f at %.0f,%.0f; "
			    "nativeSize %.0fx%.0f; scale %g", number, class_getName(object_getClass(self)), self,
			    bounds.width, bounds.height, bounds.x, bounds.y, native_size.width, native_size.height,
			    double_of(self, "scale"));
		}
		inside = false;
	}
	return bounds;
}

/* ------------------------------------------------------------------ -[CADisplay bounds] (v246's hook, kept) */

/* v246: the display of the render server has no size of its own when its window server starts; the panel's
 * size is answered then as well as when the native bounds are the panel's. */
static bool
on_panel(const struct pong_rect *native)
{
	return (native->width == 0 && native->height == 0) ||
	    (native->width == PANEL_WIDTH && native->height == PANEL_HEIGHT);
}

/* What the display says of itself.  Only getters are called. */
static void
describe(id self, const struct pong_rect *bounds, unsigned number)
{
	if (inside) {
		return;
	}
	inside = true;
	struct pong_rect native = rect_of(self, "nativeBounds");
	double scale = double_of(self, "scale"), native_scale = double_of(self, "nativeScale");
	double point_scale = double_of(self, "pointScale");
	struct pong_size mode = {0, 0};
	id current = responds(self, "currentMode") ?
	    ((id(*)(id, SEL))objc_msgSend)(self, sel_registerName("currentMode")) : nil;
	if (current) {
		mode = size_of(current, "size");
	}
	const char *verdict;
	if (bounds->width != IDENTITY_WIDTH || bounds->height != IDENTITY_HEIGHT) {
		verdict = "kept";
	} else if (native.width == 0 && native.height == 0) {
		verdict = "the identity's size while the display has no size of its own: the panel's size is answered";
	} else if (native.width == PANEL_WIDTH && native.height == PANEL_HEIGHT) {
		verdict = "the identity's size on this panel: the panel's size is answered";
	} else {
		verdict = "the identity's size, but the native bounds are those of another display: kept";
	}
	report_line("Pong Probe: display v253: call %u of -[CADisplay bounds] on %s %p: %.0fx%.0f at %.0f,%.0f; native %.0fx%.0f; "
	    "scale %g nativeScale %g pointScale %g; current mode %.0fx%.0f; %s", number,
	    class_getName(object_getClass(self)), self, bounds->width, bounds->height, bounds->x, bounds->y,
	    native.width, native.height, scale, native_scale, point_scale, mode.width, mode.height, verdict);
	inside = false;
}

static struct pong_rect
pong_bounds(id self, SEL selector)
{
	struct pong_rect bounds = original_bounds(self, selector);
	if (inside) {
		return bounds;
	}
	unsigned number = __atomic_add_fetch(&calls, 1U, __ATOMIC_RELAXED);   /* the first call is number 1 */
	const bool identity = bounds.x == 0 && bounds.y == 0 && bounds.width == IDENTITY_WIDTH &&
	    bounds.height == IDENTITY_HEIGHT;
	const bool report_now = number <= FIRST_CALLS ||
	    (number <= POWER_REPORTS_UNTIL && (number & (number - 1)) == 0);
	if (report_now) {
		describe(self, &bounds, number);
	}
	if (identity && native_allowed) {
		/* Only the display whose native size is this panel or none yet: another display keeps its own. */
		inside = true;
		struct pong_rect native = rect_of(self, "nativeBounds");
		inside = false;
		if (on_panel(&native)) {
			bounds.width = PANEL_WIDTH;
			bounds.height = PANEL_HEIGHT;
		}
	}
	return bounds;
}

/* The switch is read once, from the boot arguments of this boot. */
static bool
allowed_by_boot_arguments(void)
{
	char arguments[2048];
	size_t size = sizeof arguments;
	static const char denied[] = "pong_ca_native=0";
	if (sysctlbyname("kern.bootargs", arguments, &size, NULL, 0) != 0) {
		return true;
	}
	arguments[sizeof arguments - 1] = 0;
	return !strstr(arguments, denied);
}

#ifdef PONG_DISPLAY_HOSTTEST
/* The Mac comparison test (hosttest/run.sh) puts stand-ins under the hooks for its checks. */
void pong_display_test_origin(struct pong_rect (*origin)(id, SEL));
void pong_display_test_window_origin(struct pong_rect (*origin)(id, SEL));
void pong_display_test_server_origin(id (*origin)(id, SEL, uint32_t));
void pong_display_test_store(canvas_get_fn get, canvas_set_fn set, canvas_sync_fn sync);
void
pong_display_test_store(canvas_get_fn get, canvas_set_fn set, canvas_sync_fn sync)
{
	canvas_get = get;
	canvas_set = set;
	canvas_sync = sync;
	/* the constructor left the canvas to the test: it runs before the test program's own code can give a store */
	set_canvas(canvas_height());
}
void
pong_display_test_origin(struct pong_rect (*origin)(id, SEL))
{
	original_bounds = origin;
}
void
pong_display_test_window_origin(struct pong_rect (*origin)(id, SEL))
{
	original_display_bounds = origin;
}
void
pong_display_test_server_origin(id (*origin)(id, SEL, uint32_t))
{
	original_display_with = origin;
}
#endif

__attribute__((constructor))
static void
display_size(void)
{
#ifdef PONG_DISPLAY_HOSTTEST
	test_file = getenv("PONG_DISPLAY_TEST_FILE");
#endif
	native_allowed = allowed_by_boot_arguments();
	const char *name = getprogname();
	if (!name || strcmp(name, "backboardd")) {
		return;
	}
	/* First the canvas, while nothing has opened the framebuffer (the Mac test does it once it has a store). */
#ifndef PONG_DISPLAY_HOSTTEST
	set_canvas(canvas_height());
#endif
	Class display = objc_lookUpClass("CADisplay");
	Method method = display ? class_getInstanceMethod(display, sel_registerName("bounds")) : NULL;
	if (method) {
		original_bounds = (struct pong_rect(*)(id, SEL))method_setImplementation(method, (IMP)pong_bounds);
		report_line("Pong Probe: display v253: -[CADisplay bounds] of %s watched in %s%s",
		    class_getName(display), name, native_allowed ? "; the panel's size is answered for {1206, 2622}" :
		    " (pong_ca_native=0: only watched)");
	} else {
		report("Pong Probe: display v253: QuartzCore's CADisplay has no -bounds here; nothing changed there");
	}
	Class server = objc_lookUpClass("CAWindowServer");
	Method with = server ? class_getInstanceMethod(server, sel_registerName("displayWithDisplayId:")) : NULL;
	if (with) {
		original_display_with = (id(*)(id, SEL, uint32_t))method_setImplementation(with, (IMP)pong_display_with);
	}
	Class window_display = objc_lookUpClass("CAWindowServerDisplay");
	Method bounds = window_display ? class_getInstanceMethod(window_display, sel_registerName("bounds")) : NULL;
	if (bounds) {
		original_display_bounds = (struct pong_rect(*)(id, SEL))method_setImplementation(bounds, (IMP)pong_display_bounds);
	}
	report_line("Pong Probe: display v253: the window server%s: -[CAWindowServer displayWithDisplayId:] %s, "
	    "-[CAWindowServerDisplay bounds] %s", with || bounds ? " is watched" : "'s classes are not here",
	    with ? "watched" : "not found", bounds ? "watched" : "not found");
}
