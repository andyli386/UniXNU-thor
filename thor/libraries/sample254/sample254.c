/* SPDX-License-Identifier: MIT */
/* Pong sample v254: where the processor time of a busy process goes, which notification is posted in a storm,
 * and where the keyboard is laid out.
 *
 * Why (the log of v253, 2026-11-30).  With the keyboard up in Notes the app's main thread spent 950 to 980 ms of
 * every second in one loop: a block of AssistantServices on the main queue, UIKit, a notification, UIKit's
 * observers, AssistantServices asking for the dictation language of the keyboard language, ICU and the bundle's
 * localizations, again and again.  The lines of v253 named most frames only as "Image!<redacted>+0x38": the offset
 * counts from a symbol whose name and place are not known, so the functions could not be found in the cache.  The
 * user reports the keyboard of v253 to be misaligned, shifted a little to the right, and no line says where its
 * window and views are.
 *
 * What this library does (the kernel puts it into the same eight processes as v253's).
 *
 * 1. The sampler of v253: once a second every thread's time; in a second with 200 ms or more the stacks of the four
 *    busiest threads, innermost frame first.  A frame is now named by its place in its image, "Image+0x1234", which
 *    is the same whatever address the shared cache is loaded at, and dladdr's name follows when it has one that is
 *    not "<redacted>": "libsystem_pthread.dylib+0x6c58!_pthread_start+0x88".  44 frames are read (32 in v253).
 * 2. In Notes, Settings and Freeform: every post of NSNotificationCenter is counted by name.  A name that is
 *    posted ten times or more in one second is reported (at most eight times a name, five seconds apart): how many
 *    times in the last second, the class of the object it was posted with, and the places (in their images) the
 *    posts were made from.
 * 3. In kbd, Notes, Settings and Freeform: the place of the keyboard.  Every two seconds, on the main thread, the
 *    screen (bounds, scale, native bounds, safe area) and the windows are read; a window whose class is named
 *    Keyboard, Input, Remote, Prediction or TextEffects is written out with its root view, its first fourteen
 *    views and three views of each of the first six, every one by class and by its rectangle in the screen.  A
 *    report is made when that text differs from the last one (at most 24 reports a process).
 *
 * Limits: at most 2000 lines a process in one boot (all three together); the kernel takes the lines under their own
 * prefix and budget (PONG SAMPLE <process>[pid]: Pong Sample: v254: ...).
 *
 * Rebuilt for v256 (the file keeps its name): a thread seen for the first time is counted with nothing for that look
 * (before, its whole life was counted as the last second, so the first sample of a process said 2858 ms); the first
 * look at the keyboard waits for the sixth second and says before it touches UIKit that it begins (in v254 and v255
 * Notes and Settings died at their fourth second, by WebKit's own fault, before any look had run).
 *
 * Needs libSystem and libobjc only (UIKit is talked to through the Objective-C runtime).  Host test: hosttest/run.sh
 * (compiled with PONG_SAMPLE_HOSTTEST: the lines go to the error output, the first three seconds are looked at, and
 * the two reports are on whatever the process is; the test has stand-ins of UIApplication, UIScreen and the views).
 */
#include <CoreGraphics/CoreGraphics.h>
#include <dispatch/dispatch.h>
#include <dlfcn.h>
#include <inttypes.h>
#include <mach/arm/thread_status.h>
#include <mach/mach.h>
#include <objc/message.h>
#include <objc/objc-auto.h>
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

#define SAMPLE_PREFIX "Pong Sample: v254: "
#define SAMPLE_THREADS 160      /* the threads a process may have for every one to be followed */
#define SAMPLE_FRAMES 44        /* frame records of one stack */
#define SAMPLE_TOP 4            /* the busiest threads of a second */
#define SAMPLE_LINES 2000       /* lines a process may report in one boot */
#define SAMPLE_ROOM (1 + SAMPLE_TOP * 6)   /* lines one sample needs at most */
#define SAMPLE_THRESHOLD_MS 200 /* a second in which the process used this much is looked at */
#define SAMPLE_DENSE 30         /* qualifying seconds each sampled; then one in five */
#define SAMPLE_SKIP_SECONDS 3   /* the start of the process is not looked at (none in the Mac test) */
#ifdef PONG_SAMPLE_HOSTTEST
#undef SAMPLE_SKIP_SECONDS
#define SAMPLE_SKIP_SECONDS 0
#endif
#define SAMPLE_LINE 1000        /* the kernel's channel takes 1023 bytes and prints the line itself */
#define SAMPLE_STACK_SPAN (8 * 1024 * 1024)

#define NOTICE_NAMES 48         /* the names followed at once */
#define NOTICE_SITES 4          /* the places of one name */
#define NOTICE_STORM 10         /* posts in one second that make a name reported */
#define NOTICE_REPORTS 8        /* reports a name may have */
#define NOTICE_GAP 5            /* looks (seconds) between two reports of a name */
#define NOTICE_LINES 60         /* notice lines a process may report */
#define NOTICE_NAME 96          /* letters of a name that are printed */

#define KEYS_FIRST 6            /* the look of the sampler the first look at the keyboard waits for (six seconds in: */
                             /* the launch of an application is over, and a death at the fourth second is not the look's) */
#define KEYS_EVERY 2            /* looks of the sampler between two looks at the keyboard */
#define KEYS_REPORTS 24         /* reports a process may make */
#define KEYS_WINDOWS 8          /* windows named in the head line */
#define KEYS_KEY_WINDOWS 3      /* windows written out */
#define KEYS_CHILDREN 14        /* views of the root view that are written out */
#define KEYS_FAMILIES 6         /* of which the views below are written out too */
#define KEYS_GRANDCHILDREN 3    /* views below each of them */
#define KEYS_TEXT 16384         /* letters of one report */

/* The two calls of NSAutoreleasePool.h of Foundation, which is not included here (the library links no framework;
 * both are libobjc's). */
extern void *objc_autoreleasePoolPush(void);
extern void objc_autoreleasePoolPop(void *pool);

static uint64_t started_ms;
static unsigned lines, samples, qualifying, ticks;
static thread_t main_port;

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
#ifdef PONG_SAMPLE_HOSTTEST
	(void)!write(STDERR_FILENO, text, length);
	(void)!write(STDERR_FILENO, "\n", 1);
	return true;
#else
	if (__atomic_fetch_add(&lines, 1, __ATOMIC_RELAXED) >= SAMPLE_LINES) {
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
	char line[SAMPLE_LINE];
	va_list list;
	va_start(list, format);
	int length = vsnprintf(line, sizeof line, format, list);
	va_end(list);
	if (length <= 0 || (size_t)length >= sizeof line) {
		return false;
	}
	return emit(line);
}

static uint64_t
frame_address(uint64_t value)
{
	/* This arm64 shim also reads the frame records of arm64e guest code. */
	return value & UINT64_C(0x0000ffffffffffff);
}

/* Reads one frame record at address; false when it cannot be read. */
static bool
read_pair(uint64_t address, uint64_t pair[2])
{
	vm_size_t size = 0;
	return address && !(address & 15) &&
	    vm_read_overwrite(mach_task_self(), (vm_address_t)(uintptr_t)address, 2 * sizeof(uint64_t),
	                      (vm_address_t)(uintptr_t)pair, &size) == KERN_SUCCESS && size == 2 * sizeof(uint64_t);
}

static const char *
base_name(const char *path)
{
	const char *slash = strrchr(path, '/');
	return slash ? slash + 1 : path;
}

/* "Image+0x1234" (the place in its image: the shared cache lies at another address every boot and most of its
 * symbols have no name), followed by "!symbol+0x1c" when dladdr knows a name for the symbol at or below it. */
static void
describe(uint64_t address, char *out, size_t capacity)
{
	Dl_info info = {0};
	if (dladdr((const void *)(uintptr_t)address, &info) && info.dli_fname && info.dli_fbase &&
	    (uint64_t)info.dli_fbase <= address) {
		const int length = snprintf(out, capacity, "%.40s+0x%" PRIx64, base_name(info.dli_fname),
		    address - (uint64_t)info.dli_fbase);
		if (info.dli_sname && (uint64_t)info.dli_saddr <= address && length > 0 && (size_t)length < capacity &&
		    !strstr(info.dli_sname, "redacted")) {
			snprintf(out + length, capacity - (size_t)length, "!%.80s+0x%" PRIx64, info.dli_sname,
			    address - (uint64_t)info.dli_saddr);
		}
		return;
	}
	snprintf(out, capacity, "%" PRIx64, address);
}

/* Every thread of the process seen at the last tick, to tell what it used since. */
struct tracked {
	thread_t port;      /* a send right of this library: the name stays while the thread lives */
	uint64_t id;
	int64_t user_ms, system_ms;
	unsigned seen;      /* the tick that saw it last */
	bool main;
};

/* A thread of one second. */
struct hot {
	thread_t port;
	uint64_t id;
	int64_t ms;
	bool main, stopped;
	unsigned frames;
	uint64_t stack[SAMPLE_FRAMES];
};

static struct tracked tracked[SAMPLE_THREADS];
static unsigned tracked_count;

static struct tracked *
find_tracked(thread_t port)
{
	for (unsigned i = 0; i < tracked_count; ++i) {
		if (tracked[i].port == port) {
			return &tracked[i];
		}
	}
	return NULL;
}

/* Stops the thread, reads its registers and frame records, lets it run again.  Nothing of the process is
 * waited for while the thread is stopped: only calls into the kernel are made. */
static void
capture(struct hot *hot)
{
	if (thread_suspend(hot->port) != KERN_SUCCESS) {
		return;
	}
	arm_thread_state64_t state = {0};
	mach_msg_type_number_t words = ARM_THREAD_STATE64_COUNT;
	const kern_return_t result = thread_get_state(hot->port, ARM_THREAD_STATE64, (thread_state_t)&state, &words);
	if (result == KERN_SUCCESS) {
		/* The program counter, then the link register when the frame record at the frame pointer does not
		 * already name it: a function without a frame record of its own (a leaf, or one whose callee has none)
		 * returns to where the link register says, and the record at the frame pointer is its caller's. */
		const uint64_t sp = arm_thread_state64_get_sp(state);
		uint64_t cursor = arm_thread_state64_get_fp(state);
		uint64_t pair[2] = {0, 0};
		bool record = cursor >= sp && cursor - sp < SAMPLE_STACK_SPAN && !(cursor & 15) && read_pair(cursor, pair);
		const uint64_t link = frame_address(arm_thread_state64_get_lr(state));
		hot->stack[hot->frames++] = frame_address(arm_thread_state64_get_pc(state));
		if (record && link && link != pair[1] && hot->frames < SAMPLE_FRAMES) {
			hot->stack[hot->frames++] = link;
		}
		for (unsigned guard = 0; record && hot->frames < SAMPLE_FRAMES && guard < SAMPLE_FRAMES; ++guard) {
			hot->stack[hot->frames++] = frame_address(pair[1]);
			if (pair[0] <= cursor) {
				break;
			}
			cursor = pair[0];
			record = cursor >= sp && cursor - sp < SAMPLE_STACK_SPAN && !(cursor & 15) && read_pair(cursor, pair);
		}
	}
	(void)thread_resume(hot->port);
	hot->stopped = true;
}

/* The thread's line: what it is, its time, and its stack (continued on lines of its own). */
static void
report(const struct hot *hot, unsigned number)
{
	char line[SAMPLE_LINE], frame[168], name[32] = "";
	const struct tracked *known = find_tracked(hot->port);
	pthread_t pthread = pthread_from_mach_thread_np(hot->port);
	if (pthread) {
		(void)pthread_getname_np(pthread, name, sizeof name);
	}
	for (char *letter = name; *letter; ++letter) {
		if ((unsigned char)*letter < 0x20 || (unsigned char)*letter > 0x7e) {
			*letter = '?';
		}
	}
	int length = snprintf(line, sizeof line, SAMPLE_PREFIX "  thread %u: id %llu%s name=%.24s %lldms:", number,
	    (unsigned long long)(known ? known->id : 0), hot->main ? " (main)" : "", name[0] ? name : "-",
	    (long long)hot->ms);
	unsigned part = 0;
	for (unsigned i = 0; i < hot->frames && length > 0 && (size_t)length < sizeof line; ++i) {
		describe(hot->stack[i], frame, sizeof frame);
		if ((size_t)length + strlen(frame) + 2 >= sizeof line) {
			(void)!emit(line);
			length = snprintf(line, sizeof line, SAMPLE_PREFIX "    +%u:", ++part);
		}
		length += snprintf(line + length, sizeof line - (size_t)length, " %s", frame);
	}
	if (length > 0 && (size_t)length < sizeof line && hot->frames == 0) {
		length += snprintf(line + length, sizeof line - (size_t)length, " (no frame could be read)");
	}
	if (length > 0 && (size_t)length < sizeof line) {
		(void)!emit(line);
	}
}

/* One look: what every thread used since the last one, and, when the process was busy enough, the stacks. */
static void
tick(unsigned number)
{
	thread_act_array_t list = NULL;
	mach_msg_type_number_t count = 0;
	if (task_threads(mach_task_self(), &list, &count) != KERN_SUCCESS) {
		return;
	}
	int64_t total = 0;
	struct hot hottest[SAMPLE_TOP];
	memset(hottest, 0, sizeof hottest);

	for (mach_msg_type_number_t i = 0; i < count; ++i) {
		const thread_t thread = list[i];
		thread_basic_info_data_t info;
		mach_msg_type_number_t words = THREAD_BASIC_INFO_COUNT;
		if (thread_info(thread, THREAD_BASIC_INFO, (thread_info_t)&info, &words) != KERN_SUCCESS) {
			(void)mach_port_deallocate(mach_task_self(), thread);
			continue;
		}
		const int64_t user = (int64_t)info.user_time.seconds * 1000 + (int64_t)info.user_time.microseconds / 1000;
		const int64_t system = (int64_t)info.system_time.seconds * 1000 + (int64_t)info.system_time.microseconds / 1000;
		struct tracked *slot = find_tracked(thread);
		bool fresh = false;
		if (!slot && tracked_count < SAMPLE_THREADS) {
			/* the right that came with the list is kept, so that the thread has the same name next time */
			slot = &tracked[tracked_count++];
			memset(slot, 0, sizeof *slot);
			slot->port = thread;
			slot->main = thread == main_port;
			thread_identifier_info_data_t identity;
			words = THREAD_IDENTIFIER_INFO_COUNT;
			if (thread_info(thread, THREAD_IDENTIFIER_INFO, (thread_info_t)&identity, &words) == KERN_SUCCESS) {
				slot->id = identity.thread_id;
			}
			fresh = true;
		}
		int64_t used = 0;
		if (slot) {
			/* a thread seen for the first time has used nothing since the last look (v256: its whole life was counted */
			/* before, so the first sample of a process said 2858 ms "in the last second") */
			used = fresh ? 0 : (user + system) - (slot->user_ms + slot->system_ms);
			if (used < 0) {
				used = 0;
			}
			slot->user_ms = user;
			slot->system_ms = system;
			slot->seen = number;
		}
		if (!fresh) {
			(void)mach_port_deallocate(mach_task_self(), thread);
		}
		total += used;
		for (unsigned k = 0; k < SAMPLE_TOP; ++k) {
			if (!hottest[k].port || used > hottest[k].ms) {
				for (unsigned j = SAMPLE_TOP - 1; j > k; --j) {
					hottest[j] = hottest[j - 1];
				}
				memset(&hottest[k], 0, sizeof hottest[k]);
				hottest[k].port = thread;
				hottest[k].ms = used;
				hottest[k].main = slot ? slot->main : (thread == main_port);
				break;
			}
		}
	}
	/* threads that are gone take their right with them */
	for (unsigned i = 0; i < tracked_count; ) {
		if (tracked[i].seen != number) {
			(void)mach_port_deallocate(mach_task_self(), tracked[i].port);
			tracked[i] = tracked[--tracked_count];
		} else {
			++i;
		}
	}
	vm_deallocate(mach_task_self(), (vm_address_t)list, count * sizeof(*list));

	if (total < SAMPLE_THRESHOLD_MS) {
		return;
	}
	qualifying++;
	if (samples >= SAMPLE_DENSE && qualifying % 5 != 0) {
		return;
	}
	if (__atomic_load_n(&lines, __ATOMIC_RELAXED) + SAMPLE_ROOM > SAMPLE_LINES) {
		return;
	}
	samples++;
	/* stopped one after the other, each read at once: the second's picture, not a still life */
	for (unsigned k = 0; k < SAMPLE_TOP; ++k) {
		if (hottest[k].port && hottest[k].ms >= 8) {
			capture(&hottest[k]);
		}
	}
	if (!emit_line(SAMPLE_PREFIX "t=%llums: %lldms of processor time in the last second, %u threads; sample %u "
	    "(a second with %d ms or more)", (unsigned long long)(now_ms() - started_ms), (long long)total, count,
	    samples, SAMPLE_THRESHOLD_MS)) {
		return;
	}
	for (unsigned k = 0; k < SAMPLE_TOP; ++k) {
		if (hottest[k].stopped) {
			report(&hottest[k], k + 1);
		}
	}
}

/* ---------------------------------------------------------------- the notifications */
struct notice {
	id name;
	const char *object;       /* the class of the first object the notification was posted with */
	uint32_t count;           /* since the sampler's last look */
	uint64_t sites[NOTICE_SITES];
	unsigned site_count, reports;
	uint64_t looked;          /* the tick of the last report */
};

static struct notice notices[NOTICE_NAMES];
static unsigned notice_count, notice_lines;
static uint32_t notice_total;
static bool notice_on;
static os_unfair_lock notice_lock = OS_UNFAIR_LOCK_INIT;

static SEL sel_retain, sel_name, sel_UTF8String;

/* Called for every post: counts the name and remembers where the first posts came from. */
static void
notice_post(id name, id object, uint64_t site)
{
	if (!name) {
		return;
	}
	const char *kind = object ? class_getName(object_getClass(object)) : NULL;
	os_unfair_lock_lock(&notice_lock);
	notice_total++;
	struct notice *slot = NULL;
	for (unsigned i = 0; i < notice_count; ++i) {
		if (notices[i].name == name) {
			slot = &notices[i];
			break;
		}
	}
	if (!slot && notice_count < NOTICE_NAMES) {
		slot = &notices[notice_count++];
		memset(slot, 0, sizeof *slot);
		slot->name = ((id (*)(id, SEL))objc_msgSend)(name, sel_retain);
	}
	if (slot) {
		slot->count++;
		if (!slot->object && kind) {
			slot->object = kind;
		}
		unsigned j = 0;
		while (j < slot->site_count && slot->sites[j] != site) {
			j++;
		}
		if (slot->site_count < NOTICE_SITES && j == slot->site_count) {
			slot->sites[slot->site_count++] = site;
		}
	}
	os_unfair_lock_unlock(&notice_lock);
}

/* Once a second: the names that were posted NOTICE_STORM times or more since the last look. */
static void
notice_report(unsigned number)
{
	struct notice seen[NOTICE_NAMES];
	uint32_t total;
	if (!notice_on) {
		return;
	}
	os_unfair_lock_lock(&notice_lock);
	memcpy(seen, notices, sizeof seen);
	const unsigned count = notice_count;
	for (unsigned i = 0; i < count; ++i) {
		notices[i].count = 0;
	}
	total = notice_total;
	notice_total = 0;
	os_unfair_lock_unlock(&notice_lock);

	for (unsigned i = 0; i < count; ++i) {
		if (seen[i].count < NOTICE_STORM) {
			continue;
		}
		os_unfair_lock_lock(&notice_lock);
		bool report = notices[i].reports < NOTICE_REPORTS && (!notices[i].reports || number >= notices[i].looked + NOTICE_GAP);
		if (report) {
			notices[i].reports++;
			notices[i].looked = number;
		}
		const unsigned which = notices[i].reports;
		os_unfair_lock_unlock(&notice_lock);
		if (!report || notice_lines >= NOTICE_LINES) {
			continue;
		}

		char text[NOTICE_NAME] = "?";
		const char *letters = ((const char *(*)(id, SEL))objc_msgSend)(seen[i].name, sel_UTF8String);
		if (letters) {
			unsigned length = 0;
			for (; letters[length] && length < NOTICE_NAME - 1; ++length) {
				text[length] = (unsigned char)letters[length] >= 0x20 && (unsigned char)letters[length] <= 0x7e ?
				    letters[length] : '?';
			}
			text[length] = 0;
		}
		char line[SAMPLE_LINE], frame[168];
		int length = snprintf(line, sizeof line, SAMPLE_PREFIX "notice: \"%s\" posted %u times in the last second "
		    "(report %u of at most %u for this name); all names together: %u posts in the last second", text,
		    seen[i].count, which, NOTICE_REPORTS, total);
		if (seen[i].object) {
			length += snprintf(line + length, sizeof line - (size_t)length, "; object of class %.60s", seen[i].object);
		}
		if (length > 0 && (size_t)length < sizeof line) {
			length += snprintf(line + length, sizeof line - (size_t)length, "; posted from:");
			for (unsigned j = 0; j < seen[i].site_count && length > 0 && (size_t)length < sizeof line; ++j) {
				describe(seen[i].sites[j], frame, sizeof frame);
				if ((size_t)length + strlen(frame) + 2 >= sizeof line) {
					(void)!emit(line);
					notice_lines++;
					length = snprintf(line, sizeof line, SAMPLE_PREFIX "    +");
				}
				length += snprintf(line + length, sizeof line - (size_t)length, " %s", frame);
			}
		}
		if (length > 0 && (size_t)length < sizeof line && emit(line)) {
			notice_lines++;
		}
	}
}

static id (*post_three)(id, SEL, id, id, id);
static id (*post_two)(id, SEL, id, id);
static id (*post_one)(id, SEL, id);

static id
post_three_hook(id self, SEL command, id name, id object, id info)
{
	notice_post(name, object, frame_address((uint64_t)(uintptr_t)__builtin_return_address(0)));
	return post_three(self, command, name, object, info);
}

static id
post_two_hook(id self, SEL command, id name, id object)
{
	notice_post(name, object, frame_address((uint64_t)(uintptr_t)__builtin_return_address(0)));
	return post_two(self, command, name, object);
}

static id
post_one_hook(id self, SEL command, id notification)
{
	id name = notification ? ((id (*)(id, SEL))objc_msgSend)(notification, sel_name) : NULL;
	notice_post(name, notification, frame_address((uint64_t)(uintptr_t)__builtin_return_address(0)));
	return post_one(self, command, notification);
}

static void
notice_install(const char *name)
{
	static const struct { const char *selector; IMP hook; IMP *original; } table[] = {
		{ "postNotificationName:object:userInfo:", (IMP)post_three_hook, (IMP *)&post_three },
		{ "postNotificationName:object:", (IMP)post_two_hook, (IMP *)&post_two },
		{ "postNotification:", (IMP)post_one_hook, (IMP *)&post_one },
	};
	const Class center = objc_getClass("NSNotificationCenter");
	if (!center) {
		(void)!emit_line(SAMPLE_PREFIX "notice: in %s: no NSNotificationCenter in this process: nothing is counted", name);
		return;
	}
	unsigned hooked = 0;
	for (unsigned i = 0; i < sizeof(table) / sizeof(table[0]); ++i) {
		Method method = class_getInstanceMethod(center, sel_registerName(table[i].selector));
		if (method) {
			*table[i].original = (IMP)method_setImplementation(method, table[i].hook);
			hooked++;
		}
	}
	(void)!emit_line(SAMPLE_PREFIX "notice: in %s: the posts of NSNotificationCenter are counted (%u of 3 ways); a name "
	    "posted %u times in a second or more is reported", name, hooked, NOTICE_STORM);
}

/* ---------------------------------------------------------------- the place of the keyboard */
static SEL sel_sharedApplication, sel_windows, sel_frame, sel_windowLevel, sel_isHidden, sel_rootViewController,
    sel_view, sel_subviews, sel_count, sel_objectAtIndex, sel_bounds, sel_convertRect, sel_safeAreaInsets,
    sel_mainScreen, sel_scale, sel_nativeBounds, sel_nativeScale;

struct edge {
	double top, left, bottom, right;     /* UIEdgeInsets */
};

/* The text of one report: one line a window or a view. */
struct text {
	char *data;
	size_t length, capacity;
};

static bool
text_room(struct text *text, size_t more)
{
	if (text->length + more + 1 <= text->capacity) {
		return true;
	}
	size_t capacity = text->capacity ? text->capacity : 2048;
	while (capacity < text->length + more + 1 && capacity <= KEYS_TEXT) {
		capacity *= 2;
	}
	if (capacity > KEYS_TEXT) {
		return false;
	}
	char *grown = realloc(text->data, capacity);
	if (!grown) {
		return false;
	}
	text->data = grown;
	text->capacity = capacity;
	return true;
}

static bool __attribute__((format(printf, 2, 3)))
text_add(struct text *text, const char *format, ...)
{
	va_list list, copy;
	va_start(list, format);
	va_copy(copy, list);
	const int needed = vsnprintf(NULL, 0, format, copy);
	va_end(copy);
	if (needed < 0 || !text_room(text, (size_t)needed)) {
		va_end(list);
		return false;
	}
	text->length += (size_t)vsnprintf(text->data + text->length, text->capacity - text->length, format, list);
	va_end(list);
	return true;
}

static void __attribute__((format(printf, 2, 3)))
text_points(char out[64], const char *format, ...)
{
	va_list list;
	va_start(list, format);
	(void)vsnprintf(out, 64, format, list);
	va_end(list);
}

static void
text_rect(char out[64], CGRect rect)
{
	text_points(out, "{{%.3f,%.3f},{%.3f,%.3f}}", rect.origin.x, rect.origin.y, rect.size.width, rect.size.height);
}

static void
text_edge(char out[64], struct edge insets)
{
	text_points(out, "{%.1f,%.1f,%.1f,%.1f}", insets.top, insets.left, insets.bottom, insets.right);
}

static CGRect
rect_of(id object, SEL getter)
{
	return ((CGRect (*)(id, SEL))objc_msgSend)(object, getter);
}

static struct edge
edge_of(id object)
{
	return ((struct edge (*)(id, SEL))objc_msgSend)(object, sel_safeAreaInsets);
}

/* The part of the view that is visible (its bounds from their origin), in the coordinates of the screen: what
 * UIKit gives for the window, with the origin of the window's frame added (right while the window is not turned
 * or scaled; the frame of the window is in its own line). */
static CGRect
rect_in_screen(id view, id window)
{
	const CGRect bounds = rect_of(view, sel_bounds);
	const CGRect rect = ((CGRect (*)(id, SEL, CGRect, id))objc_msgSend)(view, sel_convertRect,
	    (CGRect){{0, 0}, bounds.size}, window);
	const CGRect frame = rect_of(window, sel_frame);
	return (CGRect){{rect.origin.x + frame.origin.x, rect.origin.y + frame.origin.y}, rect.size};
}

static id 
subviews_of(id view)
{
	return ((id (*)(id, SEL))objc_msgSend)(view, sel_subviews);
}

static unsigned
count_of(id array)
{
	const unsigned long count = array ? ((unsigned long (*)(id, SEL))objc_msgSend)(array, sel_count) : 0;
	return count > 1000 ? 1000 : (unsigned)count;
}

static id
object_at(id array, unsigned index)
{
	return ((id (*)(id, SEL, unsigned long))objc_msgSend)(array, sel_objectAtIndex, (unsigned long)index);
}

static bool
keyboard_named(const char *class)
{
	return strstr(class, "Keyboard") || strstr(class, "Input") || strstr(class, "Remote") ||
	    strstr(class, "Prediction") || strstr(class, "TextEffects");
}

/* One window: its frame, level, safe area and root view, then the views below by class and place in the screen. */
static void
keys_window(struct text *text, id window, unsigned index)
{
	char frame[64], safe[64], rect[64];
	id root = ((id (*)(id, SEL))objc_msgSend)(window, sel_rootViewController);
	root = root ? ((id (*)(id, SEL))objc_msgSend)(root, sel_view) : NULL;
	if (!root) {
		id children = subviews_of(window);
		if (count_of(children) > 0) {
			root = object_at(children, 0);
		}
	}
	text_rect(frame, rect_of(window, sel_frame));
	text_edge(safe, edge_of(window));
	(void)!text_add(text, "window %u %s %s level %.0f hidden %d safe %s; root %s\n", index,
	    class_getName(object_getClass(window)), frame,
	    ((double (*)(id, SEL))objc_msgSend)(window, sel_windowLevel),
	    ((BOOL (*)(id, SEL))objc_msgSend)(window, sel_isHidden) ? 1 : 0, safe,
	    root ? class_getName(object_getClass(root)) : "-");
	if (!root) {
		return;
	}
	text_rect(rect, rect_in_screen(root, window));
	(void)!text_add(text, "w%u %s %s\n", index, class_getName(object_getClass(root)), rect);

	id children = subviews_of(root);
	const unsigned count = count_of(children);
	const unsigned shown = count < KEYS_CHILDREN ? count : KEYS_CHILDREN;
	for (unsigned i = 0; i < shown; ++i) {
		const id child = object_at(children, i);
		text_rect(rect, rect_in_screen(child, window));
		(void)!text_add(text, "w%u.%u %s %s\n", index, i, class_getName(object_getClass(child)), rect);
		if (i < KEYS_FAMILIES) {
			id below = subviews_of(child);
			const unsigned inner = count_of(below);
			const unsigned seen = inner < KEYS_GRANDCHILDREN ? inner : KEYS_GRANDCHILDREN;
			for (unsigned j = 0; j < seen; ++j) {
				const id view = object_at(below, j);
				text_rect(rect, rect_in_screen(view, window));
				(void)!text_add(text, "w%u.%u.%u %s %s\n", index, i, j, class_getName(object_getClass(view)), rect);
			}
		}
	}
	if (shown < count) {
		(void)!text_add(text, "w%u: %u more views of the root view are not written out\n", index, count - shown);
	}
}

static bool keys_on;
static int keys_pending;        /* a look is on its way to the main thread */
static unsigned keys_reports;
static bool keys_begun;      /* the line that says the look begins was reported */
static char *keys_last;         /* the last report: nothing is said again while it is the same */

/* On the main thread: the screen, the windows, and the keyboard's windows in detail. */
static void
keys_look(void *unused)
{
	(void)unused;
	__atomic_store_n(&keys_pending, 0, __ATOMIC_RELAXED);
	if (!keys_begun) {
		/* said before UIKit is touched: a process that dies right after this line died in the look */
		keys_begun = true;
		(void)!emit_line(SAMPLE_PREFIX "keys: the first look begins at t=%llums", (unsigned long long)(now_ms() - started_ms));
	}
	id pool = objc_autoreleasePoolPush();

	const Class application_class = objc_getClass("UIApplication");
	const Class screen_class = objc_getClass("UIScreen");
	/* class_respondsToSelector would ask for a method of instances: sharedApplication is a method of the class */
	if (!application_class || !screen_class || !class_getClassMethod(application_class, sel_sharedApplication) ||
	    !class_getClassMethod(screen_class, sel_mainScreen)) {
		(void)!emit_line(SAMPLE_PREFIX "keys: no UIApplication in this process: the keyboard's place is not read");
		keys_on = false;
		objc_autoreleasePoolPop(pool);
		return;
	}
	const id application = ((id (*)(id, SEL))objc_msgSend)((id)application_class, sel_sharedApplication);
	id windows = application ? ((id (*)(id, SEL))objc_msgSend)(application, sel_windows) : NULL;
	const id screen = ((id (*)(id, SEL))objc_msgSend)((id)screen_class, sel_mainScreen);
	if (!windows || !screen) {
		objc_autoreleasePoolPop(pool);
		return;
	}

	struct text text = {0};
	char line[64], other[64], third[64];
	bool good = text_room(&text, 0);
	text_rect(line, rect_of(screen, sel_bounds));
	text_rect(other, rect_of(screen, sel_nativeBounds));
	text_edge(third, edge_of(screen));
	good = good && text_add(&text, "screen %s at %.4f; native %s at %.4f; safe %s; %u windows:", line,
	    ((double (*)(id, SEL))objc_msgSend)(screen, sel_scale), other,
	    ((double (*)(id, SEL))objc_msgSend)(screen, sel_nativeScale), third, count_of(windows));
	id key_windows[KEYS_KEY_WINDOWS];
	unsigned key_count = 0;
	const unsigned count = count_of(windows);
	for (unsigned i = 0; good && i < count && i < KEYS_WINDOWS; ++i) {
		const id window = object_at(windows, i);
		const char *kind = class_getName(object_getClass(window));
		const bool key = keyboard_named(kind);
		if (key && key_count < KEYS_KEY_WINDOWS) {
			key_windows[key_count++] = window;
		}
		text_rect(line, rect_of(window, sel_frame));
		good = text_add(&text, " %s%.40s%s", key ? "*" : "", kind, line);
	}
	good = good && text_add(&text, "\n");
	for (unsigned i = 0; good && i < key_count; ++i) {
		keys_window(&text, key_windows[i], i);
	}
	if (good && !key_count) {
		good = text_add(&text, "no window of the keyboard is in this process now\n");
	}
	if (good && keys_last && !strcmp(keys_last, text.data)) {
		free(text.data);
		objc_autoreleasePoolPop(pool);
		return;
	}
	if (good) {
		if (keys_reports < KEYS_REPORTS) {
			keys_reports++;
			/* the first line (the screen and the windows) says the report and the time; every other line
			 * goes to the kernel on its own; the text is not changed (it is kept to tell whether the next
			 * look found the same) */
			const char *next = text.data;
			const char *end = text.data + text.length;
			bool first = true;
			while (next < end) {
				const char *stop = memchr(next, '\n', (size_t)(end - next));
				const int length = stop ? (int)(stop - next) : (int)(end - next);
				if (first) {
					(void)!emit_line(SAMPLE_PREFIX "keys: report %u at t=%llums: %.*s", keys_reports,
					    (unsigned long long)(now_ms() - started_ms), length, next);
				} else {
					(void)!emit_line(SAMPLE_PREFIX "keys:   %.*s", length, next);
				}
				first = false;
				next = stop ? stop + 1 : end;
			}
		} else if (keys_reports == KEYS_REPORTS) {
			keys_reports++;
			(void)!emit_line(SAMPLE_PREFIX "keys: the keyboard's place changed again; no more reports (at most %u)",
			    KEYS_REPORTS);
		}
		free(keys_last);
		keys_last = text.data;
	} else {
		free(text.data);
	}
	objc_autoreleasePoolPop(pool);
}

static void *
sampler(void *unused)
{
	const struct timespec second = {1, 0};
	(void)unused;
	for (;;) {
		(void)nanosleep(&second, NULL);
		if (__atomic_load_n(&lines, __ATOMIC_RELAXED) >= SAMPLE_LINES) {
			break;
		}
		if (++ticks <= SAMPLE_SKIP_SECONDS) {
			continue;
		}
		tick(ticks);
		notice_report(ticks);
		if (keys_on && ticks >= KEYS_FIRST && ticks % KEYS_EVERY == 0 &&
		    !__atomic_load_n(&keys_pending, __ATOMIC_RELAXED)) {
			__atomic_store_n(&keys_pending, 1, __ATOMIC_RELAXED);
			dispatch_async_f(dispatch_get_main_queue(), NULL, keys_look);
		}
	}
	return NULL;
}

static bool
named(const char *name, const char *const *names, unsigned count)
{
	if (!name) {
		return false;
	}
	for (unsigned i = 0; i < count; ++i) {
		if (!strcmp(name, names[i])) {
			return true;
		}
	}
	return false;
}

__attribute__((constructor))
static void
sample_start(void)
{
#ifdef PONG_SAMPLE_HOSTTEST
	/* the program of the test has both reports, whatever it is called */
	static const char *const notice_names[] = { NULL };
	static const char *const keys_names[] = { NULL };
#else
	static const char *const notice_names[] = { "MobileNotes", "Preferences", "Freeform" };
	static const char *const keys_names[] = { "kbd", "MobileNotes", "Preferences", "Freeform" };
#endif
	started_ms = now_ms();
	main_port = mach_thread_self();
	const char *name = getprogname();
	notice_on = named(name, notice_names, sizeof(notice_names) / sizeof(notice_names[0]));
	keys_on = named(name, keys_names, sizeof(keys_names) / sizeof(keys_names[0]));
#ifdef PONG_SAMPLE_HOSTTEST
	notice_on = keys_on = true;
#endif

	sel_retain = sel_registerName("retain");
	sel_name = sel_registerName("name");
	sel_UTF8String = sel_registerName("UTF8String");
	sel_sharedApplication = sel_registerName("sharedApplication");
	sel_windows = sel_registerName("windows");
	sel_frame = sel_registerName("frame");
	sel_windowLevel = sel_registerName("windowLevel");
	sel_isHidden = sel_registerName("isHidden");
	sel_rootViewController = sel_registerName("rootViewController");
	sel_view = sel_registerName("view");
	sel_subviews = sel_registerName("subviews");
	sel_count = sel_registerName("count");
	sel_objectAtIndex = sel_registerName("objectAtIndex:");
	sel_bounds = sel_registerName("bounds");
	sel_convertRect = sel_registerName("convertRect:toView:");
	sel_safeAreaInsets = sel_registerName("safeAreaInsets");
	sel_mainScreen = sel_registerName("mainScreen");
	sel_scale = sel_registerName("scale");
	sel_nativeBounds = sel_registerName("nativeBounds");
	sel_nativeScale = sel_registerName("nativeScale");

	if (notice_on) {
		notice_install(name ? name : "?");
	}
	if (keys_on) {
		(void)!emit_line(SAMPLE_PREFIX "keys: in %s: the place of the keyboard's window and views is read on the main "
		    "thread (\"w<n>\" is a window of the keyboard and \"w<n>.<i>\" its view i, by class and rectangle in the "
		    "screen, in points)",
		    name ? name : "?");
	}

	pthread_attr_t attributes;
	pthread_t thread;
	if (pthread_attr_init(&attributes) != 0 ||
	    pthread_attr_setdetachstate(&attributes, PTHREAD_CREATE_DETACHED) != 0 ||
	    pthread_create(&thread, &attributes, sampler, NULL) != 0) {
		(void)!emit_line(SAMPLE_PREFIX "in %s pid %d: the sampling thread could not be made", name ? name : "?",
		    (int)getpid());
		return;
	}
	pthread_attr_destroy(&attributes);
	(void)!emit_line(SAMPLE_PREFIX "in %s pid %d: every thread's time is read once a second; a second in which the "
	    "process uses %d ms or more has the stacks of its %d busiest threads reported (at most %u lines)",
	    name ? name : "?", (int)getpid(), SAMPLE_THRESHOLD_MS, SAMPLE_TOP, SAMPLE_LINES);
}
