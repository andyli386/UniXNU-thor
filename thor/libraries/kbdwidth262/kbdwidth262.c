/* SPDX-License-Identifier: MIT */
/* Pong keyboard width v262: the container of the system keyboard as wide as the screen, in every application.
 *
 * Why (the logs of v260 and v261, 2026-11-30).  The panel is 480 points wide (1440 over 3: MobileGestalt and
 * UIKit's screen traits for the keyboard agree), and the keyboard's layout is laid out for 480; but UIKit gives the
 * keyboard's container (UIKeyboardAutomatic) the width of the device's class, 414 points:
 * +[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:] returned 414 by 226 for the screen
 * traits of a 480-point screen.  The container was 414 wide around a keyboard laid out for 480, centred at x = 33
 * when it came and at x = 0 after a key was pressed (the misalignment and the drift the user saw), and while it was
 * too narrow the "123" page could not come (the key was found by the hit test and the page stayed).  With the width
 * raised in four processes (v261) the container was 480 wide at x = 0 and the numbers page came.
 *
 * What this library does.  One hook, +[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:]:
 * when UIKit made the keyboard narrower than the width the screen traits give (keyboardWidth) and the traits are
 * not those of a floating or a split keyboard, the width of the screen is returned instead; the height stays.
 * The traits are read only when the object says it answers (these are Apple's objects); nothing else is asked.
 * It is quiet where UIKit is not there.  The first raises are reported (at most 3 lines in a process).
 *
 * The kernel puts it into every application (the executable under /Applications, /System/Applications or in an
 * application's container) and into SpringBoard; a process that keeps coming back is not given it after its twelfth
 * start.  Lines go to the kernel's channel under "Pong Keyboard: " (PONG KEYBOARD <process>[pid]: ...).
 * Needs libSystem and libobjc.  Host test: hosttest/run.sh (PONG_KBDWIDTH_HOSTTEST: the lines go to the error
 * output; a stand-in of the star answers with the device's width).
 */
#include <CoreGraphics/CGGeometry.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/sysctl.h>
#include <unistd.h>

#define KEYBOARD_PREFIX "Pong Keyboard: v262: "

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
