/* SPDX-License-Identifier: MIT */
/* Pong sample v257: where the processor time of a busy process goes, with the stacks; the names posted to
 * NSNotificationCenter in a storm; and the frames of the keyboard's views, read after UIKit's own work (passively).
 *
 * Why (the log of v252, 2026-11-29).  THOR LOAD V252 names the processes: with a touch the machine spends 2.7 to
 * 3.9 processor-seconds a second (kernel_task 775 ms, backboardd 668, SpringBoard 200, the app in front 1.0 to 1.5 s
 * when the keyboard is up); with nothing touched the render server still makes 27 to 33 frames a second at 1.2 to
 * 1.7 processor-seconds a second, and in Notes with the keyboard up, nothing touched, Notes burns 1.0 to 1.5 s a
 * second for ten frames.  No line said in which threads, or in what code.  The log capture (libpong-logcap-v247)
 * takes the tail of each process's own log; what redraws is not logged by Apple's frameworks.
 *
 * What this library does.  The kernel puts it into the render server, SpringBoard, the keyboard, Settings, Notes,
 * Freeform, InputUI, the shortcut runner and Reminders.  A thread of its own looks once a second at every thread of
 * the process (thread_info: user and system time), adds what each used in that second, and when the process used
 * 200 ms or more it stops the four busiest threads one after the other just long enough to read their registers and
 * frame records (nothing else runs in this library while one of them is stopped, so no lock of the process is waited
 * for), lets them run again, and then names the frames: "Image+0x1234" (the place in its image, the same whatever
 * address the shared cache is loaded at), followed by "!symbol+0x1c" where dladdr knows a symbol whose name is not
 * "<redacted>" (the main executable and the libraries that are not in the shared cache).  One line says the second
 * (the time since the library was loaded, the process's processor time, its threads), then one line or more for each
 * thread: its number, its identifier, whether it is the main thread, its name as pthread knows it, its time in that
 * second, and its stack, innermost frame first.  A thread seen for the first time has used nothing since the last
 * look.  In Notes, Settings and Freeform the posts of NSNotificationCenter are counted by name (a name posted ten
 * times or more in a second is reported with the places the posts come from).  In Reminders and Freeform four
 * methods of the keyboard's own views are wrapped (two of UIInputSetHostView, the frame of UIRemoteKeyboardWindow,
 * the layout of UIKeyboardViewControllerView), and a quarter of a second after UIKit has run one of them the view
 * and the views below it are read (frame, bounds, the views below: nothing is asked of UIKit from outside its own
 * work, for the look of v254 that asked UIKit for the application, its windows and the screen killed every process
 * in which it began) and reported when they changed: "Pong Sample: v257: keys: report N at t=...ms: after ...: v
 * <Class> {{x,y},{w,h}} {{x,y},{w,h}}", then one line a view below: "v.0.1 <Class> {{...}} {{...}}".  The look of
 * v254 is gone.
 *
 * Limits: every qualifying second is sampled for the first 30 samples, then one in five; at most 2000 lines a
 * process in one boot; the first three seconds after the library is loaded are not looked at.  The kernel takes the
 * lines under their own prefix and budget (PONG SAMPLE <process>[pid]: Pong Sample: v257: ...).
 *
 * Needs libSystem and libobjc only.  Host test: hosttest/run.sh (compiled with PONG_SAMPLE_HOSTTEST: the lines go
 * to the error output; stand-ins of NSNotificationCenter and of the keyboard's window and host view).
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

#define SAMPLE_PREFIX "Pong Sample: v257: "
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

/* ---------------------------------------------------------------- the keyboard, passively */
/* Why passive (the logs of v254, v255 and v256, 2026-11-30): the look of v254 asked UIKit, on the main thread, for
 * the application, its windows and the screen, and in every process in which it began (Notes and Settings, nineteen
 * times in three boots) the process was dead one to ten milliseconds later by a signal 6, an abort without a report.
 * Which of those questions killed was not learned.  So nothing is asked of UIKit from outside its own work: four
 * methods of the keyboard's own views are wrapped; when UIKit has run one of them, the view and the views below it
 * are read a quarter of a second later (their frame, their bounds and the views below only) and reported when they
 * changed.  Only in Reminders and Freeform, where a death would be borne. */
#define PROBE_REPORTS 10        /* reports a process may make */
#define PROBE_DEPTH 3           /* levels of views below the probed view that are written out */
#define PROBE_VIEWS 8           /* views of one level that are written out */
#define PROBE_TEXT 16384        /* letters of one report */
#define PROBE_SETTLE_MS 250     /* the views are read this long after the last of UIKit's changes */

static SEL sel_frame, sel_bounds, sel_subviews, sel_count, sel_objectAtIndex;

extern void objc_storeStrong(id *location, id object);    /* keeps an object while its address is held here */

enum { PROBE_WINDOW, PROBE_HOST, PROBE_CONTROLLER, PROBE_KINDS };

static const char *const probe_titles[PROBE_KINDS] = {
	"the keyboard's window was moved",
	"the keyboard's host view was moved or laid out",
	"the keyboard controller's view was laid out",
};

/* One view a kind (kept until the report), a mark that says it changed, and the text of its last report */
static id probe_views[PROBE_KINDS];
static bool probe_changed[PROBE_KINDS];
static char *probe_last[PROBE_KINDS];
static int probe_waiting;               /* a report is on its way to the main thread */
static bool probe_read;                 /* the views were read at least once */
static unsigned probe_reports;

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
	while (capacity < text->length + more + 1 && capacity <= PROBE_TEXT) {
		capacity *= 2;
	}
	if (capacity > PROBE_TEXT) {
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

static void
text_rect(char out[64], CGRect rect)
{
	(void)snprintf(out, 64, "{{%.3f,%.3f},{%.3f,%.3f}}", rect.origin.x, rect.origin.y, rect.size.width, rect.size.height);
}

static CGRect
rect_of(id object, SEL getter)
{
	return ((CGRect (*)(id, SEL))objc_msgSend)(object, getter);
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

/* A view, its class, its frame and its bounds, then the views below it: "v.0.1" is the second view of the first
 * view of the probed view.  A line that does not fit is left out whole. */
static void
view_lines(struct text *text, id view, unsigned depth, const char *path)
{
	char frame[64], bounds[64];
	text_rect(frame, rect_of(view, sel_frame));
	text_rect(bounds, rect_of(view, sel_bounds));
	(void)!text_add(text, "%s %s %s %s\n", path, class_getName(object_getClass(view)), frame, bounds);
	if (depth == 0) {
		return;
	}
	id children = subviews_of(view);
	const unsigned count = count_of(children);
	for (unsigned i = 0; i < count && i < PROBE_VIEWS; ++i) {
		char below[32];
		(void)snprintf(below, sizeof below, "%s.%u", path, i);
		view_lines(text, object_at(children, i), depth - 1, below);
	}
}

/* What a view of the keyboard looks like now: reported when it differs from the view's last report. */
static void
probe_after(id view, const char *title, unsigned kind)
{
	if (!view) {
		return;
	}
	id pool = objc_autoreleasePoolPush();
	struct text text = {0};
	if (text_room(&text, 0)) {
		view_lines(&text, view, PROBE_DEPTH, "v");
	}
	if (text.length && probe_last[kind] && !strcmp(probe_last[kind], text.data)) {
		free(text.data);
		objc_autoreleasePoolPop(pool);
		return;
	}
	if (text.length) {
		if (probe_reports < PROBE_REPORTS) {
			probe_reports++;
			/* the first line says the report and the time; every other line goes to the kernel on its own;
			 * the text is not changed (it is kept to tell whether the next report found the same) */
			const char *next = text.data;
			const char *end = text.data + text.length;
			bool first = true;
			while (next < end) {
				const char *stop = memchr(next, '\n', (size_t)(end - next));
				const int length = stop ? (int)(stop - next) : (int)(end - next);
				if (first) {
					(void)!emit_line(SAMPLE_PREFIX "keys: report %u at t=%llums: after %s: %.*s", probe_reports,
					    (unsigned long long)(now_ms() - started_ms), title, length, next);
				} else {
					(void)!emit_line(SAMPLE_PREFIX "keys:   %.*s", length, next);
				}
				first = false;
				next = stop ? stop + 1 : end;
			}
		} else if (probe_reports == PROBE_REPORTS) {
			probe_reports++;
			(void)!emit_line(SAMPLE_PREFIX "keys: the keyboard's views changed again; no more reports (at most %u)",
			    PROBE_REPORTS);
		}
		free(probe_last[kind]);
		probe_last[kind] = text.data;
	} else {
		free(text.data);
	}
	objc_autoreleasePoolPop(pool);
}

/* On the main thread, a quarter of a second after the last change: every view that changed is read.  Said once
 * before the first read: a process that dies right after that line died in the read. */
static void
probe_flush(void *unused)
{
	(void)unused;
	__atomic_store_n(&probe_waiting, 0, __ATOMIC_RELAXED);
	for (unsigned kind = 0; kind < PROBE_KINDS; ++kind) {
		if (!probe_changed[kind]) {
			continue;
		}
		probe_changed[kind] = false;
		if (!probe_read) {
			probe_read = true;
			(void)!emit_line(SAMPLE_PREFIX "keys: the views of the keyboard are read for the first time, %d ms after the "
			    "last of UIKit's changes", PROBE_SETTLE_MS);
		}
		probe_after(probe_views[kind], probe_titles[kind], kind);
		objc_storeStrong(&probe_views[kind], NULL);
	}
}

/* UIKit ran one of the wrapped methods on this view: the view is kept and marked, and a report is asked for (one
   at a time); nothing more is done once the reports are used up.  UIKit calls these on the main thread. */
static void
probe_mark(id view, unsigned kind)
{
	if (probe_reports > PROBE_REPORTS) {
		return;
	}
	objc_storeStrong(&probe_views[kind], view);
	probe_changed[kind] = true;
	if (!__atomic_exchange_n(&probe_waiting, 1, __ATOMIC_RELAXED)) {
		dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW, (int64_t)PROBE_SETTLE_MS * NSEC_PER_MSEC),
		    dispatch_get_main_queue(), NULL, probe_flush);
	}
}

static void (*host_frame_original)(id, SEL, CGRect);
static void (*host_layout_original)(id, SEL);
static void (*window_frame_original)(id, SEL, CGRect);
static void (*controller_layout_original)(id, SEL);

static void
host_frame_hook(id self, SEL command, CGRect frame)
{
	host_frame_original(self, command, frame);
	probe_mark(self, PROBE_HOST);
}

static void
host_layout_hook(id self, SEL command)
{
	host_layout_original(self, command);
	probe_mark(self, PROBE_HOST);
}

static void
window_frame_hook(id self, SEL command, CGRect frame)
{
	window_frame_original(self, command, frame);
	probe_mark(self, PROBE_WINDOW);
}

static void
controller_layout_hook(id self, SEL command)
{
	controller_layout_original(self, command);
	probe_mark(self, PROBE_CONTROLLER);
}

/* The hook takes the place of the method for this class: its own method, or (when the class has none) an override
 * of the inherited one.  False when the class or the method does not exist. */
static bool
probe_class(const char *class_name, const char *selector, IMP hook, IMP *original)
{
	const Class cls = objc_getClass(class_name);
	if (!cls) {
		return false;
	}
	const SEL command = sel_registerName(selector);
	unsigned count = 0;
	Method *list = class_copyMethodList(cls, &count);
	Method own = NULL;
	for (unsigned i = 0; i < count; ++i) {
		if (method_getName(list[i]) == command) {
			own = list[i];
		}
	}
	free(list);
	if (own) {
		*original = method_setImplementation(own, hook);
		return true;
	}
	const Method inherited = class_getInstanceMethod(cls, command);
	if (!inherited) {
		return false;
	}
	*original = method_getImplementation(inherited);
	return class_addMethod(cls, command, hook, method_getTypeEncoding(inherited));
}

static unsigned
probe_install(const char *name)
{
	unsigned hooked = 0;
	hooked += probe_class("UIInputSetHostView", "setFrame:", (IMP)host_frame_hook, (IMP *)&host_frame_original);
	hooked += probe_class("UIInputSetHostView", "layoutSubviews", (IMP)host_layout_hook, (IMP *)&host_layout_original);
	hooked += probe_class("UIRemoteKeyboardWindow", "setFrame:", (IMP)window_frame_hook, (IMP *)&window_frame_original);
	hooked += probe_class("UIKeyboardViewControllerView", "layoutSubviews", (IMP)controller_layout_hook,
	    (IMP *)&controller_layout_original);
	(void)!emit_line(SAMPLE_PREFIX "keys: in %s: %u of 4 methods of the keyboard's views are wrapped (the views are read "
	    "%d ms after UIKit's own work: their frame, their bounds and the views below; nothing is asked of UIKit "
	    "otherwise; at most %u reports)", name, hooked, PROBE_SETTLE_MS, PROBE_REPORTS);
	return hooked;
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
	/* the program of the test has both, whatever it is called */
	static const char *const notice_names[] = { NULL };
	static const char *const probe_names[] = { NULL };
#else
	static const char *const notice_names[] = { "MobileNotes", "Preferences", "Freeform" };
	/* the passive report of the keyboard's views: only where a crash would be borne (the look of v254 killed
	 * every application it ran in, and nothing says these wrappers are harmless on the phone until they run) */
	static const char *const probe_names[] = { "Reminders", "Freeform" };
#endif
	started_ms = now_ms();
	main_port = mach_thread_self();
	const char *name = getprogname();
	notice_on = named(name, notice_names, sizeof(notice_names) / sizeof(notice_names[0]));
	const bool probe_on = named(name, probe_names, sizeof(probe_names) / sizeof(probe_names[0]));
#ifdef PONG_SAMPLE_HOSTTEST
	notice_on = true;
	const bool probe_always = true;
#else
	const bool probe_always = false;
#endif

	sel_retain = sel_registerName("retain");
	sel_name = sel_registerName("name");
	sel_UTF8String = sel_registerName("UTF8String");
	sel_frame = sel_registerName("frame");
	sel_subviews = sel_registerName("subviews");
	sel_count = sel_registerName("count");
	sel_objectAtIndex = sel_registerName("objectAtIndex:");
	sel_bounds = sel_registerName("bounds");

	if (notice_on) {
		notice_install(name ? name : "?");
	}
	if (probe_on || probe_always) {
		(void)!probe_install(name ? name : "?");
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
