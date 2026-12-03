/* SPDX-License-Identifier: MIT */
/* Pong keyboard v267: the container of the system keyboard as wide as the screen, in every application (v262), and
 * the lists of keyboards made to name the Chinese layout that this system has, in SpringBoard (v267).
 *
 * Why the width (the logs of v260 and v261, 2026-11-30).  The panel is 480 points wide (1440 over 3: MobileGestalt and
 * UIKit's screen traits for the keyboard agree), and the keyboard's layout is laid out for 480; but UIKit gives the
 * keyboard's container (UIKeyboardAutomatic) the width of the device's class, 414 points:
 * +[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:] returned 414 by 226 for the screen
 * traits of a 480-point screen.  The container was 414 wide around a keyboard laid out for 480, centred at x = 33
 * when it came and at x = 0 after a key was pressed (the misalignment and the drift the user saw), and while it was
 * too narrow the "123" page could not come (the key was found by the hit test and the page stayed).  With the width
 * raised in four processes (v261) the container was 480 wide at x = 0 and the numbers page came.
 *
 * What the library does about the width.  One hook, +[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:]:
 * when UIKit made the keyboard narrower than the width the screen traits give (keyboardWidth) and the traits are
 * not those of a floating or a split keyboard, the width of the screen is returned instead; the height stays.
 * The traits are read only when the object says it answers (these are Apple's objects); nothing else is asked.
 * It is quiet where UIKit is not there.  The first raises are reported (at most 3 lines in a process).
 *
 * Why the lists (the log of v266, 2026-12-01).  The stock list of the system was written for an iPhone:
 * AppleKeyboards is [zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic, emoji@sw=Emoji], but
 * the ten-key Pinyin (Pinyin10) is a layout of the iPhone that this iPadOS has not got; it has the full Pinyin
 * layout, zh_Hans-Pinyin@sw=Pinyin-Simplified.  UIKit gave the enabled keyboard as the Pinyin it has, but the order
 * the globe follows was kept under the name that is not there: com.apple.keyboard.preferences held
 * KeyboardsCurrentAndNext = [en_US@sw=QWERTY, en_US@sw=QWERTY, zh_Hans-Pinyin@sw=Pinyin10-Simplified] at the end of
 * the boot, the current keyboard twice, so the globe of the English keyboard had nothing to go to.  In that boot the
 * globe took the emoji keyboard from English and from Chinese; the Chinese keyboard came the first time it was
 * added in Settings and could not be reached again ("切换到英语键盘后就找不到切换按钮了").
 *
 * What the library does about the lists.  In backboardd first (v268: the keyboard's own process, which decides where the
 * globe goes, starts at 44 s, before SpringBoard, and keeps the lists it read at its start: on v267 the lists were made
 * right in SpringBoard at 63 s and the globe still took the emoji keyboard), when the library is loaded and again after
 * 2, 5, 10 and 20 seconds; then in SpringBoard, when the library is loaded and again after 15, 60 and 240 seconds:
 * five values are read through CoreFoundation's preferences (AppleKeyboards of the global domain;
 * KeyboardsCurrentAndNext, KeyboardLayoutLastUsedForKeyboard, KeyboardLastUsedForLanguage and KeyboardLastUsed of
 * com.apple.keyboard.preferences); every name of a keyboard that begins with the ten-key Pinyin's identifier is made
 * to begin with the Pinyin layout's identifier instead (what follows, the hardware keyboard, stays); a value is
 * written only when something in it changed, and then the three notifications of the keyboard's settings are posted,
 * so that the processes that have the lists already (the keyboard's own process starts before SpringBoard) read them
 * again.  Nothing is written when nothing names the layout that is not there.  The calls into CoreFoundation go
 * through a table, which the host test replaces: the test never touches this Mac's preferences.
 *
 * The kernel puts the library into every application (the executable under /Applications, /System/Applications or in
 * an application's container), into SpringBoard and, for the lists, into backboardd; a process that keeps coming back
 * is not given it after its twelfth start.  Lines go to the kernel's channel under "Pong Keyboard: " (PONG KEYBOARD <process>[pid]: ...).
 * Needs libSystem, libobjc and CoreFoundation.  Host test: hosttest/run.sh (PONG_KBDWIDTH_HOSTTEST: the lines go to the
 * error output; a stand-in of the star answers with the device's width; the preferences are a store of the test).
 */
#include <CoreFoundation/CFPreferences.h>
#include <CoreGraphics/CGGeometry.h>
#include <dispatch/dispatch.h>
#include <notify.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/sysctl.h>
#include <unistd.h>

#define KEYBOARD_PREFIX "Pong Keyboard: v267: "

static SEL sel_responds, sel_keyboardWidth, sel_isFloating, sel_isSplit, sel_identifier, sel_UTF8String;
static CGSize (*size_original)(id, SEL, id, id, long long);

static bool
emit_line(const char *format, ...) __attribute__((format(printf, 1, 2)));
static bool
emit_line(const char *format, ...)
{
	char line[512];
	va_list list;
	va_start(list, format);
	int length = vsnprintf(line, sizeof line, format, list);
	va_end(list);
	if (length <= 0 || (size_t)length >= sizeof line) {
		return false;
	}
#ifdef PONG_KBDWIDTH_HOSTTEST
	(void)!write(STDERR_FILENO, line, (size_t)length);
	(void)!write(STDERR_FILENO, "\n", 1);
	return true;
#else
	(void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)length + 1);
	return true;
#endif
}

extern void thor_install_keyboard_dock(void);
void thor_globe_event(const char *phase, CGPoint point)
{
    static unsigned lines;
    if (lines++ < 128)
        (void)!emit_line(KEYBOARD_PREFIX "dock v284: %s point=%.1f,%.1f", phase, point.x, point.y);
}

void thor_dock_report(const char *name, const char *image, CGRect from, CGRect to, BOOL placed)
{
	const char *kind = placed ? "dock v283: placed" : "dock v283: observed";
	(void)!emit_line(KEYBOARD_PREFIX "%s id=%.72s image=%.72s frame=%.1f,%.1f %.1fx%.1f %s=%.1f,%.1f %.1fx%.1f",
	    kind, name, image, from.origin.x, from.origin.y, from.size.width, from.size.height,
	    placed ? "new" : "visible", to.origin.x, to.origin.y, to.size.width, to.size.height);
}

/* Whether the object says it answers a getter: nothing is sent to an object that does not. */
static bool
answers(id object, SEL getter)
{
	return object && ((bool (*)(id, SEL, SEL))objc_msgSend)(object, sel_responds, getter);
}

/* The size UIKit computes for an input mode, with the keyboard as wide as the screen. */
static CGSize
size_hook(id cls, SEL command, id mode, id traits, long long type)
{
	const CGSize made = size_original(cls, command, mode, traits, type);
	if (!answers(traits, sel_keyboardWidth) || !answers(traits, sel_isFloating) || !answers(traits, sel_isSplit)) {
		return made;
	}
	const double screen = ((double (*)(id, SEL))objc_msgSend)(traits, sel_keyboardWidth);
	const bool floating = ((bool (*)(id, SEL))objc_msgSend)(traits, sel_isFloating);
	const bool split = ((bool (*)(id, SEL))objc_msgSend)(traits, sel_isSplit);
	/* only a keyboard narrower than its screen by a width worth raising, and no wider than a screen can be */
	if (floating || split || !(screen >= 320 && screen <= 2000) || !(made.width >= 200) ||
	    !(made.width < screen) || !(screen - made.width >= 8) || !(made.height > 0)) {
		return made;
	}
	static unsigned reports;
	if (reports < 3) {
		reports++;
		char identifier[160];
		identifier[0] = 0;
		if (answers(mode, sel_identifier)) {
			const id text = ((id (*)(id, SEL))objc_msgSend)(mode, sel_identifier);
			if (answers(text, sel_UTF8String)) {
				(void)snprintf(identifier, sizeof identifier, "%s", ((const char *(*)(id, SEL))objc_msgSend)(text, sel_UTF8String));
			}
		}
		for (char *letter = identifier; *letter; ++letter) {
			if ((unsigned char)*letter < 0x20 || (unsigned char)*letter > 0x7e) {
				*letter = '?';
			}
		}
		(void)!emit_line(KEYBOARD_PREFIX "the keyboard for %s was made %.0f by %.0f for a screen %.0f points wide; "
		    "%.0f by %.0f is returned (%u)", identifier[0] ? identifier : "-", made.width, made.height, screen, screen,
		    made.height, reports);
	}
	return CGSizeMake(screen, made.height);
}

/* ---- v267: the lists of keyboards ------------------------------------------------------------------------ */

#define LISTS_ABSENT "zh_Hans-Pinyin@sw=Pinyin10-Simplified"     /* the iPhone's ten-key Pinyin: not on this system */
#define LISTS_PRESENT "zh_Hans-Pinyin@sw=Pinyin-Simplified"      /* the Pinyin layout that is here */
#define LISTS_PLACES 5
#define LISTS_DOMAIN "com.apple.keyboard.preferences"
#define LISTS_NOTIFICATIONS 3

static const char *const lists_notifications[LISTS_NOTIFICATIONS] = {
    "AppleKeyboardsPreferencesChangedNotification",
    "AppleKeyboardsSettingsChangedNotification",
    "AppleKeyboardsInternalSettingsChangedNotification",
};

/* The calls into CoreFoundation's preferences and notifications.  The host test replaces the table. */
struct pong_kbd_lists_calls {
	CFTypeRef (*copy)(CFStringRef key, CFStringRef application);
	void (*set)(CFStringRef key, CFTypeRef value, CFStringRef application, CFStringRef user, CFStringRef host);
	Boolean (*synchronize)(CFStringRef application);
	void (*post)(const char *name);
};

static CFTypeRef
lists_copy(CFStringRef key, CFStringRef application)
{
	return CFPreferencesCopyAppValue(key, application);
}

static void
lists_set(CFStringRef key, CFTypeRef value, CFStringRef application, CFStringRef user, CFStringRef host)
{
	CFPreferencesSetValue(key, value, application, user, host);
}

static Boolean
lists_synchronize(CFStringRef application)
{
	return CFPreferencesAppSynchronize(application);
}

static void
lists_post(const char *name)
{
	/* the Darwin notification center, as TextInput and Settings tell the processes of a change of the settings */
	(void)notify_post(name);
}

static struct pong_kbd_lists_calls lists_calls = {lists_copy, lists_set, lists_synchronize, lists_post};
/* Where the lists are made: backboardd, which starts before the keyboard's own process, and SpringBoard. */
static const char *const lists_places[] = {"backboardd", "SpringBoard"};
static const char *(*lists_name)(void) = getprogname;

static unsigned lists_place(void);
static const char *lists_process(void);

struct pong_kbd_lists_result {
	unsigned changed;              /* names made to name the layout that is here */
	unsigned written, domains;     /* preference domains written, and to write */
	unsigned posted;               /* notifications posted */
	unsigned per[LISTS_PLACES];   /* what changed in each of the five values */
};

/* A keyboard's name that begins with the identifier of the ten-key Pinyin comes back beginning with the Pinyin
 * layout's identifier instead (a new object); anything else, or what does not fit, gives NULL. */
static CFStringRef
lists_present_name(CFTypeRef name)
{
	if (!name || CFGetTypeID(name) != CFStringGetTypeID()) {
		return NULL;
	}
	char text[160];
	if (!CFStringGetCString(name, text, sizeof text, kCFStringEncodingUTF8) ||
	    strncmp(text, LISTS_ABSENT, sizeof LISTS_ABSENT - 1) != 0) {
		return NULL;
	}
	const size_t head = sizeof LISTS_ABSENT - 1, present = sizeof LISTS_PRESENT - 1;
	const size_t rest = strlen(text + head);
	if (strlen(text) >= sizeof text - 1 || present + rest >= sizeof text) {
		return NULL;
	}
	memmove(text + present, text + head, rest + 1);
	memcpy(text, LISTS_PRESENT, present);
	return CFStringCreateWithCString(NULL, text, kCFStringEncodingUTF8);
}

/* How many names in the value name the layout that is not there (a name, an array of names, or a dictionary whose
 * values are names); when there are, *out is a new value of the same kind with those names made present. */
static unsigned
lists_in_value(CFTypeRef value, CFTypeRef *out)
{
	*out = NULL;
	if (!value) {
		return 0;
	}
	const CFTypeID kind = CFGetTypeID(value);
	if (kind == CFArrayGetTypeID()) {
		const CFIndex count = CFArrayGetCount(value);
		unsigned changed = 0;
		for (CFIndex i = 0; i < count; ++i) {
			CFTypeRef present = lists_present_name(CFArrayGetValueAtIndex(value, i));
			if (present) {
				changed++;
				CFRelease(present);
			}
		}
		if (changed && count) {
			CFMutableArrayRef made = CFArrayCreateMutable(NULL, count, &kCFTypeArrayCallBacks);
			for (CFIndex i = 0; made && i < count; ++i) {
				CFTypeRef present = lists_present_name(CFArrayGetValueAtIndex(value, i));
				CFArrayAppendValue(made, present ? present : CFArrayGetValueAtIndex(value, i));
				if (present) {
					CFRelease(present);
				}
			}
			*out = made;
		}
		return changed;
	}
	if (kind == CFDictionaryGetTypeID()) {
		const CFIndex count = CFDictionaryGetCount(value);
		const void **keys = NULL, **values = NULL;
		unsigned changed = 0;
		if (count > 0 && count < 64) {
			keys = CFAllocatorAllocate(NULL, 2 * (CFIndex)sizeof(keys[0]) * count, 0);
			values = keys ? keys + count : NULL;
		}
		if (!keys) {
			return 0;
		}
		CFDictionaryGetKeysAndValues(value, keys, values);
		for (CFIndex n = 0; n < count; ++n) {
			CFTypeRef present = lists_present_name((CFTypeRef)values[n]);
			if (present) {
				changed++;
				CFRelease(present);
			}
		}
		if (changed) {
			CFMutableDictionaryRef made = CFDictionaryCreateMutableCopy(NULL, 0, value);
			if (made) {
				for (CFIndex n = 0; n < count; ++n) {
					CFTypeRef present = lists_present_name((CFTypeRef)values[n]);
					if (present) {
						CFDictionarySetValue(made, keys[n], present);
						CFRelease(present);
					}
				}
				*out = made;
			}
		}
		CFAllocatorDeallocate(NULL, keys);
		return changed;
	}
	CFTypeRef present = lists_present_name(value);
	if (!present) {
		return 0;
	}
	*out = present;
	return 1;
}

/* Makes the five values name the layout that is here; a value is written only when something in it changed. */
static struct pong_kbd_lists_result
lists_fix(void)
{
	struct pong_kbd_lists_result result;
	memset(&result, 0, sizeof result);
	const struct {
		CFStringRef application, key;
	} places[LISTS_PLACES] = {
	    {kCFPreferencesAnyApplication, CFSTR("AppleKeyboards")},
	    {CFSTR(LISTS_DOMAIN), CFSTR("KeyboardsCurrentAndNext")},
	    {CFSTR(LISTS_DOMAIN), CFSTR("KeyboardLayoutLastUsedForKeyboard")},
	    {CFSTR(LISTS_DOMAIN), CFSTR("KeyboardLastUsedForLanguage")},
	    {CFSTR(LISTS_DOMAIN), CFSTR("KeyboardLastUsed")},
	};
	const CFStringRef domains[2] = {kCFPreferencesAnyApplication, CFSTR(LISTS_DOMAIN)};
	bool dirty[2] = {false, false};
	for (unsigned i = 0; i < LISTS_PLACES; ++i) {
		CFTypeRef value = lists_calls.copy(places[i].key, places[i].application);
		if (!value) {
			continue;
		}
		CFTypeRef made = NULL;
		const unsigned changed = lists_in_value(value, &made);
		CFRelease(value);
		if (!changed || !made) {
			continue;
		}
		result.per[i] = changed;
		result.changed += changed;
		lists_calls.set(places[i].key, made, places[i].application, kCFPreferencesCurrentUser, kCFPreferencesAnyHost);
		CFRelease(made);
		dirty[i == 0 ? 0 : 1] = true;
	}
	for (unsigned d = 0; d < 2; ++d) {
		if (dirty[d]) {
			result.domains++;
			if (lists_calls.synchronize(domains[d])) {
				result.written++;
			}
		}
	}
	for (unsigned n = 0; n < LISTS_NOTIFICATIONS && result.changed; ++n) {
		lists_calls.post(lists_notifications[n]);
		result.posted++;
	}
	return result;
}

/* One line for a check that changed something, or (once in a process) for the first that changed nothing. */
static void
lists_report(const struct pong_kbd_lists_result *result)
{
	static bool quiet_said;
	if (!result->changed) {
		if (!quiet_said) {
			quiet_said = true;
			(void)!emit_line(KEYBOARD_PREFIX "in %s the lists of keyboards were checked: none names the ten-key Pinyin "
			    "layout, which this system has not got (nothing is written)", lists_process());
		}
		return;
	}
	char what[64];
	size_t used = (size_t)snprintf(what, sizeof what, "%u", result->per[0]);
	for (unsigned i = 1; i < LISTS_PLACES && used < sizeof what; ++i) {
		used += (size_t)snprintf(what + used, sizeof what - used, ", %u", result->per[i]);
	}
	(void)!emit_line(KEYBOARD_PREFIX "in %s the lists of keyboards named the ten-key Pinyin layout, which this system "
	    "has not got (the stock list of an iPhone): %u names are made to name the Pinyin layout that is here, in "
	    "AppleKeyboards, KeyboardsCurrentAndNext, KeyboardLayoutLastUsedForKeyboard, KeyboardLastUsedForLanguage and "
	    "KeyboardLastUsed (%s); the preferences were written (%u of %u domains); %u notifications are posted", lists_process(),
	    result->changed, what, result->written, result->domains, result->posted);
}

/* In which of the two places this process is: 0 nowhere, 1 backboardd, 2 SpringBoard. */
static unsigned
lists_place(void)
{
	const char *name = lists_name();
	if (!name) {
		return 0;
	}
	for (unsigned i = 0; i < sizeof lists_places / sizeof lists_places[0]; ++i) {
		if (!strcmp(name, lists_places[i])) {
			return i + 1;
		}
	}
	return 0;
}

/* The process's name for the lines (the test names its stand-ins). */
static const char *
lists_process(void)
{
	const char *name = lists_name();
	return name ? name : "?";
}

#ifndef PONG_KBDWIDTH_HOSTTEST
static void
lists_check(void *unused)
{
	(void)unused;
	if (!lists_place()) {
		return;
	}
	struct pong_kbd_lists_result result = lists_fix();
	lists_report(&result);
}
#endif

#ifdef PONG_KBDWIDTH_HOSTTEST
/* The test's way in: its calls instead of CoreFoundation's, its store never being this Mac's preferences. */
__attribute__((visibility("default")))
void
pong_kbd_lists_hooks(CFTypeRef (*copy)(CFStringRef, CFStringRef),
    void (*set)(CFStringRef, CFTypeRef, CFStringRef, CFStringRef, CFStringRef), Boolean (*synchronize)(CFStringRef),
    void (*post)(const char *), const char *(*name)(void))
{
	lists_calls.copy = copy;
	lists_calls.set = set;
	lists_calls.synchronize = synchronize;
	lists_calls.post = post;
	lists_name = name;
}

__attribute__((visibility("default")))
struct pong_kbd_lists_result
pong_kbd_lists_run(void)
{
	struct pong_kbd_lists_result result;
	memset(&result, 0, sizeof result);
	if (!lists_place()) {
		return result;
	}
	result = lists_fix();
	lists_report(&result);
	return result;
}
#endif

__attribute__((constructor))
static void
keyboard_lists_load(void)
{
#ifndef PONG_KBDWIDTH_HOSTTEST
	const unsigned place = lists_place();
	if (!place) {
		return;
	}
	/* at once, and again while the system starts: in backboardd closely (the keyboard's own process comes 12 s
	 * after it), in SpringBoard more widely; a check costs five reads and writes only when something names the
	 * layout that is not there */
	static const uint64_t again_early[] = {2, 5, 10, 20}, again_late[] = {15, 60, 240};
	const uint64_t *const again = place == 1 ? again_early : again_late;
	const unsigned again_count = place == 1 ? 4 : 3;
	static dispatch_queue_t queue;
	if (!queue) {
		queue = dispatch_queue_create("pong.keyboard.lists", DISPATCH_QUEUE_SERIAL);
	}
	if (!queue) {
		return;
	}
	for (unsigned i = 0; i < again_count; ++i) {
		dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)again[i] * NSEC_PER_SEC), queue, ^{
			lists_check(NULL);
		});
	}
	dispatch_async(queue, ^{
		lists_check(NULL);
	});
#endif
}

__attribute__((constructor))
static void
keyboard_width_load(void)
{
	sel_responds = sel_registerName("respondsToSelector:");
	sel_keyboardWidth = sel_registerName("keyboardWidth");
	sel_isFloating = sel_registerName("isFloating");
	sel_isSplit = sel_registerName("isSplit");
	sel_identifier = sel_registerName("identifier");
	sel_UTF8String = sel_registerName("UTF8String");
	thor_install_keyboard_dock();
	const Class cls = objc_getClass("UIKeyboardLayoutStar");
	Method method = cls ? class_getClassMethod(cls, sel_registerName("keyboardSizeForInputMode:screenTraits:keyboardType:")) : NULL;
	if (!method) {
		return;
	}
	size_original = (CGSize (*)(id, SEL, id, id, long long))method_getImplementation(method);
	method_setImplementation(method, (IMP)size_hook);
	const char *name = getprogname();
	(void)!emit_line(KEYBOARD_PREFIX "in %s: 1 of 1 methods of the keyboard's size are wrapped (the width of the keyboard "
	    "is raised to the width of the screen when UIKit made it narrower; nothing else is touched)", name ? name : "?");
}
