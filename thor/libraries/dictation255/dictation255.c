/* SPDX-License-Identifier: MIT */
/* Pong dictation v255: the loop between AssistantServices and UIKit about the dictation language, mended in UIKit.
 * Rebuilt for v256 (the file keeps its name): the third hook is made on the instance method, two more answers of
 * UIKit are kept, and every tell that reaches UIKit is reported.
 *
 * Why (the log of v254, 2026-11-30).  Notes, Settings and Photos were killed by the watchdog four seconds after
 * their launch ("scene-update watchdog transgression: exhausted real (wall clock) time allowance of 10.00 seconds"),
 * and with the keyboard up the app could not type (v252, v253).  The sampler of v254 names every frame: the main
 * thread ran this round, hundreds of times a second:
 *   a block of AssistantServices on the main queue
 *     -> -[UIDictationConnection dictationConnnectionDidChangeAvailability:]
 *     -> -[UIDictationController dictationConnnectionDidChangeAvailability:] posts a notification
 *     -> -[UISystemKeyboardDockController updateDockItemsVisibility] (and other observers)
 *     -> +[UIDictationController dictationIsFunctional], -[UIKBInputDelegateManager ...]
 *     -> -[UIKeyboardInputModeController isDictationLanguageEnabled:]
 *     -> -[UIKeyboardInputModeController updateEnabledDictationLanguages:]   (the language is not in the dictionary)
 *     -> -[UIKeyboardInputModeController updateEnabledDictationAndSLSLanguagesWithCompletionBlock:]
 *     -> -[UIKeyboardInputModeController suggestedDictationLanguagesForDeviceLanguage] -> AssistantServices
 *     -> -[AFPreferences _languageCodeWithFallback:] -> ICU, and an os_log error every round: "No language code
 *        saved, but Assistant is enabled - returning: %@"
 * and the update makes AssistantServices tell UIKit again that the availability changed.  The phone's
 * com.apple.assistant.support holds no "Language Code" (the Siri language was never set), so every answer is
 * computed anew and the dictionary of enabled languages never comes to hold the language that is asked for.
 *
 * What the log of v255 showed (2026-11-30, 13:30): three of the four hooks were in place (the third was looked for
 * as a class method: suggestedDictationLanguagesForDeviceLanguage is a method of the instance); in Photos and
 * Reminders the tells came milliseconds apart and were held back; the user could type letters again.  The user
 * could not switch the keyboard to its numbers: if tells keep coming, the one that reaches UIKit each second may
 * make UIKit load the keyboard again.
 *
 * What this library does, in UIKit (AssistantServices is loaded by UIKit when it is first needed, so UIKit is the
 * place where every round passes).  Six hooks:
 *   1. -[UIKeyboardInputModeController isDictationLanguageEnabled:]: once an answer was given for a language it is
 *      answered again for 30 s without asking, so the update is not started by every round.
 *   2. -[UIDictationConnection dictationIsAvailableForLanguage:]: the same, per language.
 *   3. -[UIKeyboardInputModeController suggestedDictationLanguagesForDeviceLanguage] (an instance method): the
 *      answer is kept 30 s.
 *   4. -[UIKeyboardInputModeController updateEnabledDictationLanguages:]: the dictionary is kept 30 s when UIKit is
 *      asked without the argument (the way the round asks); with the argument UIKit is asked every time.
 *   5. +[UIDictationController activeSLSDictationLanguages]: kept 30 s.
 *   6. -[UIDictationConnection dictationConnnectionDidChangeAvailability:]: the first tell goes through at once;
 *      a later one within a second is dropped and one follows a second later, so the round cannot run faster
 *      than once a second whatever starts it.  Every tell that reaches UIKit is reported (at most 40).
 * Each hook reports its first answer ("Pong Dictation: v255: ..."), at most 80 lines a process.
 *
 * The kernel puts it into every application (the executable under /Applications or in an application's container)
 * and into SpringBoard; a process that keeps coming back is not given it after its twelfth start.  Lines go to the
 * kernel's channel under "Pong Dictation: " (PONG DICTATION <process>[pid]: ...).  Needs libSystem and libobjc.
 * Host test: hosttest/run.sh (PONG_DICTATION_HOSTTEST: the lines go to the error output; stand-ins of the two
 * classes of UIKit count how often they are asked).
 */
#include <dispatch/dispatch.h>
#include <inttypes.h>
#include <mach/mach.h>
#include <objc/message.h>
#include <objc/runtime.h>
#include <os/lock.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>

#define PREFIX "Pong Dictation: v255: "
#define LINES 80                 /* lines a process may report in one boot */
#define TELLS 40                 /* tells that reach UIKit, of which each is reported */
#define LANGUAGES 16             /* languages whose answers are kept */
#define KEEP_MS 30000            /* how long an answer of UIKit is given again without asking */
#define GAP_MS 1000              /* the least time between two tells of a changed availability that reach UIKit */
#define CACHED_REPORT 1000       /* the first report of answers given from a kept one */
#define NAME 96                  /* letters of a language that are printed */

static unsigned reported __attribute__((unused));     /* lines the process has reported */

static uint64_t
now_ms(void)
{
	struct timespec now = {0};
	(void)clock_gettime(CLOCK_MONOTONIC, &now);
	return (uint64_t)now.tv_sec * 1000 + (uint64_t)now.tv_nsec / 1000000;
}

/* One line to the kernel console, under the budget; false when the line was not taken. */
static bool
emit(const char *text)
{
	size_t length = strlen(text);
	if (!length || length >= 1023) {
		return false;
	}
#ifdef PONG_DICTATION_HOSTTEST
	(void)!write(STDERR_FILENO, text, length);
	(void)!write(STDERR_FILENO, "\n", 1);
	return true;
#else
	if (__atomic_fetch_add(&reported, 1, __ATOMIC_RELAXED) >= LINES) {
		return false;
	}
	(void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, (void *)text, length + 1);
	return true;
#endif
}

static bool
emit_line(const char *format, ...) __attribute__((format(printf, 1, 2)));
static bool
emit_line(const char *format, ...)
{
	char line[1000];
	va_list list;
	va_start(list, format);
	int length = vsnprintf(line, sizeof line, format, list);
	va_end(list);
	if (length <= 0 || (size_t)length >= sizeof line) {
		return false;
	}
	return emit(line);
}

static SEL sel_retain, sel_release, sel_same, sel_UTF8String, sel_count;


/* The letters of an object, for a line; "?" when it has none. */
static void
letters_of(id object, char out[NAME])
{
	const char *letters = object ? ((const char *(*)(id, SEL))objc_msgSend)(object, sel_UTF8String) : NULL;
	unsigned length = 0;
	if (letters) {
		for (; letters[length] && length < NAME - 1; ++length) {
			out[length] = (unsigned char)letters[length] >= 0x20 && (unsigned char)letters[length] <= 0x7e ?
			    letters[length] : '?';
		}
	}
	out[length] = 0;
}

static id
kept_reference(id object)
{
	return object ? ((id (*)(id, SEL))objc_msgSend)(object, sel_retain) : NULL;
}

static void
drop_reference(id object)
{
	if (object) {
		((void (*)(id, SEL))objc_msgSend)(object, sel_release);
	}
}

/* ---------------------------------------------------------------- 1 and 2: a kept answer of UIKit for a language */
struct kept {
	id language;      /* retained */
	bool answer;      /* the last answer of UIKit */
	bool valid;
	bool asking;      /* UIKit is being asked now */
	int64_t at;       /* when it answered */
	unsigned cached;  /* answers given from the kept one */
};

struct keeper {
	struct kept items[LANGUAGES];
	const char *what;  /* "enabled for dictation" or "available for dictation" */
	os_unfair_lock lock;
};

static bool
keeper_answer(struct keeper *keeper, id language, id self, SEL command, BOOL (*original)(id, SEL, id))
{
	const int64_t now = now_ms();
	unsigned slot = LANGUAGES;
	bool report = false, cached_report = false;
	os_unfair_lock_lock(&keeper->lock);
	for (unsigned i = 0; i < LANGUAGES; ++i) {
		const struct kept *item = &keeper->items[i];
		if (item->language && (item->language == language ||
		    ((BOOL (*)(id, SEL, id))objc_msgSend)(item->language, sel_same, language))) {
			slot = i;
			break;
		}
	}
	if (slot < LANGUAGES) {
		struct kept *item = &keeper->items[slot];
		if (item->valid && now - item->at < KEEP_MS) {
			item->cached++;
			cached_report = item->cached == CACHED_REPORT;
			const bool answer = item->answer;
			os_unfair_lock_unlock(&keeper->lock);
			if (cached_report) {
				(void)!emit_line(PREFIX "%s: a kept answer was given %u times without asking UIKit", keeper->what,
				    CACHED_REPORT);
			}
			return answer;
		}
		/* being asked in another thread: the last answer is given again meanwhile */
		if (item->asking) {
			const bool answer = item->answer;
			os_unfair_lock_unlock(&keeper->lock);
			return answer;
		}
		item->asking = true;
	} else {
		for (unsigned i = 0; i < LANGUAGES; ++i) {
			if (!keeper->items[i].language) {
				slot = i;
				break;
			}
		}
		if (slot < LANGUAGES) {
			keeper->items[slot].language = kept_reference(language);
			keeper->items[slot].asking = true;
			report = true;
		}
	}
	os_unfair_lock_unlock(&keeper->lock);

	if (slot == LANGUAGES) {
		/* no room: UIKit is asked every time */
		return original(self, command, language);
	}
	const bool answer = original(self, command, language);
	os_unfair_lock_lock(&keeper->lock);
	struct kept *item = &keeper->items[slot];
	item->answer = answer;
	item->at = now_ms();
	item->valid = true;
	item->asking = false;
	os_unfair_lock_unlock(&keeper->lock);
	if (report) {
		char text[NAME];
		letters_of(language, text);
		(void)!emit_line(PREFIX "\"%s\" %s: UIKit's answer was %s; it is given again for %d ms without asking", text,
		    keeper->what, answer ? "yes" : "no", KEEP_MS);
	}
	return answer;
}

static BOOL (*enabled_original)(id, SEL, id);
static struct keeper enabled_keeper = { .what = "enabled for dictation" };

static BOOL
enabled_hook(id self, SEL command, id language)
{
	return keeper_answer(&enabled_keeper, language, self, command, enabled_original);
}

static BOOL (*available_original)(id, SEL, id);
static struct keeper available_keeper = { .what = "available for dictation" };

static BOOL
available_hook(id self, SEL command, id language)
{
	return keeper_answer(&available_keeper, language, self, command, available_original);
}

/* ---------------------------------------------------------------- 3, 4 and 5: a kept object of UIKit */
struct kept_object {
	os_unfair_lock lock;
	const char *what;      /* what the object is, for a line */
	id object;             /* retained; NULL until UIKit answered once */
	bool asking;           /* UIKit is being asked now */
	int64_t at;            /* when UIKit answered */
	unsigned cached;       /* answers given from the kept one */
};

/* UIKit is asked once; its object is given again for KEEP_MS. */
static id
object_answer(struct kept_object *kept, id self, SEL command, id (*original)(id, SEL, id))
{
	const int64_t now = now_ms();
	bool cached_report = false;
	os_unfair_lock_lock(&kept->lock);
	if (kept->object && now - kept->at < KEEP_MS) {
		kept->cached++;
		cached_report = kept->cached == CACHED_REPORT;
		const id object = kept->object;
		os_unfair_lock_unlock(&kept->lock);
		if (cached_report) {
			(void)!emit_line(PREFIX "%s were given %u times without asking UIKit", kept->what, CACHED_REPORT);
		}
		return object;
	}
	const bool first = kept->object == NULL;
	/* being asked in another thread: the last object is given again meanwhile */
	if (kept->asking) {
		const id object = kept->object;
		os_unfair_lock_unlock(&kept->lock);
		return object;
	}
	kept->asking = true;
	os_unfair_lock_unlock(&kept->lock);

	/* the third argument is passed as zero: the method of the dictionary takes its flag in it, and the two others
	 * take nothing there */
	const id answer = original(self, command, 0);
	os_unfair_lock_lock(&kept->lock);
	id old = kept->object;
	kept->object = kept_reference(answer);
	kept->at = now_ms();
	kept->asking = false;
	os_unfair_lock_unlock(&kept->lock);
	drop_reference(old);
	if (first) {
		const unsigned count = answer ? (unsigned)((unsigned long (*)(id, SEL))objc_msgSend)(answer, sel_count) : 0;
		(void)!emit_line(PREFIX "the device has %u %s: given again for %d ms without asking", count, kept->what,
		    KEEP_MS);
	}
	return answer;
}

static id (*suggested_original)(id, SEL, id);   /* a method of two arguments: the third is passed as zero */
static struct kept_object suggested_keeper = { .what = "suggested dictation languages" };

static id
suggested_hook(id self, SEL command)
{
	return object_answer(&suggested_keeper, self, command, suggested_original);
}

static id (*languages_original)(id, SEL, id);
static struct kept_object languages_keeper = { .what = "entries in the dictionary of enabled dictation languages" };

static id
languages_hook(id self, SEL command, BOOL flagged)
{
	/* Asked with the flag, UIKit is asked: only the dictionary that the round asks for again and again (without
	 * it) is kept.  The flag is one byte to the caller: it is read as that, not as the whole register. */
	if (flagged) {
		return languages_original(self, command, (id)(uintptr_t)flagged);
	}
	return object_answer(&languages_keeper, self, command, languages_original);
}

static id (*sls_original)(id, SEL, id);
static struct kept_object sls_keeper = { .what = "languages of active dictation for the speech listener" };

static id
sls_hook(id self, SEL command)
{
	return object_answer(&sls_keeper, self, command, sls_original);
}

/* ---------------------------------------------------------------- 6: the tells of a changed availability */
static void (*availability_original)(id, SEL, id);
static os_unfair_lock availability_lock = OS_UNFAIR_LOCK_INIT;
static int64_t availability_last;
static bool availability_had, availability_trailing;
static unsigned availability_dropped, availability_forwarded;

struct later {
	id self, connection;
	SEL command;
};

static void
availability_deliver(void *pointer)
{
	struct later later = *(struct later *)pointer;
	free(pointer);
	/* the tell that was held back: it goes through as it came, and is counted and reported like the others */
	os_unfair_lock_lock(&availability_lock);
	availability_trailing = false;
	availability_forwarded++;
	const unsigned forwarded = availability_forwarded;
	const unsigned dropped = availability_dropped;
	availability_last = now_ms();
	os_unfair_lock_unlock(&availability_lock);
	if (forwarded <= TELLS) {
		(void)!emit_line(PREFIX "tell %u of a changed dictation availability reaches UIKit (%u dropped before it)",
		    forwarded, dropped);
	}
	availability_original(later.self, later.command, later.connection);
	drop_reference(later.self);
	drop_reference(later.connection);
}

static void
availability_hook(id self, SEL command, id connection)
{
	const int64_t now = now_ms();
	const int64_t since = availability_had ? now - availability_last : GAP_MS;
	bool tell = since >= GAP_MS, schedule = false;
	unsigned forwarded = 0, dropped = 0;
	os_unfair_lock_lock(&availability_lock);
	if (tell) {
		availability_had = true;
		availability_last = now;
		availability_forwarded++;
		forwarded = availability_forwarded;
		dropped = availability_dropped;
	} else {
		availability_dropped++;
		dropped = availability_dropped;
		if (!availability_trailing) {
			availability_trailing = true;
			schedule = true;
		}
	}
	os_unfair_lock_unlock(&availability_lock);
	if (tell) {
		if (forwarded <= TELLS) {
			(void)!emit_line(PREFIX "tell %u of a changed dictation availability reaches UIKit (%u dropped before it)",
			    forwarded, dropped);
		}
		availability_original(self, command, connection);
		return;
	}
	if (dropped == 1) {
		(void)!emit_line(PREFIX "a second tell of a changed dictation availability came %lld ms after the last: it waits, "
		    "and the later ones follow one a second", (long long)since);
	}
	if (!schedule) {
		return;
	}
	struct later *later = calloc(1, sizeof *later);
	if (!later) {
		os_unfair_lock_lock(&availability_lock);
		availability_trailing = false;
		os_unfair_lock_unlock(&availability_lock);
		return;
	}
	later->self = kept_reference(self);
	later->connection = kept_reference(connection);
	later->command = command;
	dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW, GAP_MS * NSEC_PER_MSEC), dispatch_get_main_queue(), later,
	    availability_deliver);
}

/* ---------------------------------------------------------------- the hooks */

static bool
hook_instance(const char *class_name, const char *selector, IMP replacement, IMP *original)
{
	const Class cls = objc_getClass(class_name);
	Method method = cls ? class_getInstanceMethod(cls, sel_registerName(selector)) : NULL;
	if (!method) {
		return false;
	}
	*original = method_setImplementation(method, replacement);
	return true;
}

static bool
hook_class(const char *class_name, const char *selector, IMP replacement, IMP *original)
{
	const Class cls = objc_getClass(class_name);
	Method method = cls ? class_getClassMethod(cls, sel_registerName(selector)) : NULL;
	if (!method) {
		return false;
	}
	*original = method_setImplementation(method, replacement);
	return true;
}

__attribute__((constructor))
static void
dictation_start(void)
{
	sel_retain = sel_registerName("retain");
	sel_release = sel_registerName("release");
	sel_same = sel_registerName("isEqual:");
	sel_UTF8String = sel_registerName("UTF8String");
	sel_count = sel_registerName("count");

	enabled_keeper.lock = OS_UNFAIR_LOCK_INIT;
	available_keeper.lock = OS_UNFAIR_LOCK_INIT;
	suggested_keeper.lock = OS_UNFAIR_LOCK_INIT;
	languages_keeper.lock = OS_UNFAIR_LOCK_INIT;
	sls_keeper.lock = OS_UNFAIR_LOCK_INIT;

	unsigned hooked = 0;
	hooked += hook_instance("UIKeyboardInputModeController", "isDictationLanguageEnabled:", (IMP)enabled_hook,
	    (IMP *)&enabled_original);
	hooked += hook_instance("UIDictationConnection", "dictationIsAvailableForLanguage:", (IMP)available_hook,
	    (IMP *)&available_original);
	/* a method of the instance (v255 looked for it on the class and found nothing) */
	hooked += hook_instance("UIKeyboardInputModeController", "suggestedDictationLanguagesForDeviceLanguage",
	    (IMP)suggested_hook, (IMP *)&suggested_original);
	hooked += hook_instance("UIKeyboardInputModeController", "updateEnabledDictationLanguages:", (IMP)languages_hook,
	    (IMP *)&languages_original);
	hooked += hook_class("UIDictationController", "activeSLSDictationLanguages", (IMP)sls_hook, (IMP *)&sls_original);
	hooked += hook_instance("UIDictationConnection", "dictationConnnectionDidChangeAvailability:",
	    (IMP)availability_hook, (IMP *)&availability_original);
	const char *name = getprogname();
	if (hooked) {
		(void)!emit_line(PREFIX "in %s pid %d: %u of 6 hooks are in place in UIKit (the answers about the "
		    "dictation language are kept %d ms; tells of a changed availability follow one a second)", name ? name : "?",
		    (int)getpid(), hooked, KEEP_MS);
	}
}
