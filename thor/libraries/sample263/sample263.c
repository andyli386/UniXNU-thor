/* SPDX-License-Identifier: MIT */
/* Pong sample v263: where the processor time of a busy process goes (user or kernel) and what a call into the kernel and a change of thread cost: sixteen looks
 * at chance instants at each of its busiest
 * threads
 * in a second, tallied by place; the names posted to NSNotificationCenter in a storm; the keyboard in the application
 * that shows it (the traits of its screen, the size computed for it, its views, the keys hit), read after UIKit's own
 * work; and the frames of an abort.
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
 * times or more in a second is reported with the places the posts come from).  In Reminders, Freeform, Notes and Settings four
 * methods of the keyboard's own views are wrapped (two of UIInputSetHostView, the frame of UIRemoteKeyboardWindow,
 * the layout of UIKeyboardViewControllerView), and a quarter of a second after UIKit has run one of them the view
 * and the views below it are read (frame, bounds, the views below: nothing is asked of UIKit from outside its own
 * work, for the look of v254 that asked UIKit for the application, its windows and the screen killed every process
 * in which it began) and reported when they changed: "Pong Sample: v257: keys: report N at t=...ms: after ...: v
 * <Class> {{x,y},{w,h}} {{x,y},{w,h}}", {"x,y},{w,h}}", then one line a view below: "v.0.1 <Class> {{...}} {{...}}".  The look of
 * v254 is gone.
 *
 * v258: the library's own thread is never read (it was, whenever it was among the four busiest threads of a second, and a
 * thread that suspends itself stays suspended: the sampling of the render server and of SpringBoard had ended in their
 * first minute since v254); an abort of the process says its frames ("Pong Sample: v263: abort: ...": a handler of
 * SIGABRT and one of uncaught exceptions chained over the handler in place; a letter outside the lower code page comes
 * as \xHH, for the kernel's channel takes none other); the passive report of the keyboard's host view runs in Notes and
 * Settings as well.
 *
 * v259: (1) a profile, not a still life.  The busiest threads (at most four) of a second that used 200 ms or more are
 * watched in the following second: eight looks each (one a tenth of a second); every look stops the thread only for
 * two calls and the reading of its frame records straight from its own stack (with a call into the kernel for every
 * record, a thread stayed stopped for a quarter of a second and more at some samples of v258: the sampler itself made
 * frames drop), and is tallied by the place it found (the four innermost frames).  The report of a second (when it
 * qualified) says for each thread its time, its looks and its longest stop, the places by their count, and the whole
 * stack of the first: "thread N: id ... 496ms in the second looked at: 8 looks (the thread was stopped for at most 130 us
 * at a time): 5x
 * Image+0x... <- Image+0x... <- ...; 3x ..." and "thread N: stack of the first place: ...".  (2) The keyboard is
 * read in the applications that show it, not in InputUI: the star is laid out and touched in the application's own
 * process (the stacks of v258), and the tracer of v258 never ran.  Eight methods: the six of v258 on
 * UIKeyboardLayoutStar, its class method keyboardSizeForInputMode:screenTraits:keyboardType: and the initialiser of
 * UIKBScreenTraits; the views below the star and below its keyplane view (the keys) are written out too.
 *
 * v260: (1) the question to GraphicsServices and MobileGestalt is asked once, after the first line of the keyboard,
 * and every answer is read through the guarded readers (in v259 it came first and sent `count` to the canvas sizes,
 * which are data: Notes, Settings and Reminders died nine times); the reading runs in the host test with the answers
 * of the test.  (2) A watch is told or given up at every busy tick and begun again at a quiet one (in v259 the looks
 * of one thread piled up through 28 quiet seconds, 224 of them, and after the first twenty seconds the reports held
 * no thread).  (3) Sixteen looks a second at chance instants of the first eight tenths: one look every hundred
 * milliseconds stands at the same phase of the 120 Hz frames each time.  (4) The first forty busy seconds are told,
 * then one in four.
 *
 * v261: (1) a thread's line tells the user's part and the kernel's part of its time apart; (2) once in every process
 * (the 12th tick) the cost of a call into the kernel is measured on the library's own thread: getpid, a sysctl, a
 * mach message sent and received by itself, thread_info of itself, a sleep of 200 us, the wake of another thread and
 * its answer, in wall and in processor microseconds a call ("cost of a call in <process> (wall us and processor us
 * for one call): getpid 1.20/0.80; ...").  In v260 the four busiest threads of the render server were found waiting
 * in 1740 of 1778 looks while they used 14.5 s of processor time: the time goes inside these calls.  (3) The
 * keyboard's container was 414 points wide (the device's class) around a keyboard laid out for 480: the width that
 * +[UIKeyboard defaultSizeForInterfaceOrientation:] and +[UIKeyboardLayoutStar keyboardSizeForInputMode:...]
 * return is raised to the screen's (MobileGestalt's main-screen-width over its scale).  (4) -[UIKeyboardLayoutStar
 * setKeyplaneName:] is wrapped: the "123" key is found by the hit test and the page stays.
 *
 * v262: (1) the cost of a change of thread ("a dispatch"), measured once in every process right after the calls: a
 * thread that only runs in user mode is stopped twenty times (how long thread_suspend takes to return, and whether the
 * thread was found in its loop), once more while eight threads run in user mode at the lowest priority of service; the
 * wake of another thread and its answer is measured again with those eight threads running; and the user's and the
 * kernel's part of the time of this thread are read after two milliseconds in user mode and after five hundred calls
 * of sysctlbyname ("cost of a dispatch in <process>: ...").  In v261 the busiest thread of the render server was found
 * at the entry of a call into the kernel in 82 % of the looks while 84 % of its time was the user's: either a look
 * does not stop a thread where it runs, or the time is not counted as it seems.  (2) The globe:
 * -[UIKeyboardInputModeController nextInputModeInPreferenceListForTraits:updatePreference:skipEmoji:] is wrapped;
 * what the keyboard holds, the input modes enabled, active and selectable, the last used, the one planned and the one
 * taken are written out.  In v261 the Chinese keyboard came by the globe in Settings and never again after the English
 * layout was changed.  (3) Forty lines of sizes and traits (six before).
 *
 * v263: the sampler no longer ends a process.  A thread can end between the listing of the threads (which saw it
 * alive) and the watch a tick asks for: its port is dead then and no right can be kept (mach_port_mod_refs answers
 * KERN_INVALID_RIGHT).  Until now the watch was made without a right, and when the thread was found gone and its
 * last right let go, the letting go of the watch named a port that no longer was: iOS ends a process for that
 * (EXC_GUARD, kGUARD_EXC_INVALID_NAME).  In v261 SpringBoard was ended so twice at every boot (pids 5 and 229,
 * 8.7 s were lost before the desktop), each time within 50 us of the sampler's last report line.  A watch that
 * takes no right is not made (the first three such threads are told), and a right once taken is let go with
 * mach_port_deallocate, which works for a dead name as well.
 *
 * v273 (2026-12-02; found by an independent review of the libraries of v270 to v272): what an uncaught exception says
 * can no longer throw (an exception thrown in the handler of one ends the process without a line).  The keys of a
 * userInfo are put in the order of their letters by this library itself (until v272 they were sorted by compare:,
 * which a key may not answer); a value is read as an error only when it is an NSError; a userInfo that is no
 * dictionary gives no line; an object that is no exception is said by its class and its description; and at most
 * three lines are written, the last counting what was not written (until v272 a fourth came after three).  And the
 * later looks of the globe's switcher no longer write "again" over the name of the process, which the lines of the
 * costs print.
 *
 * Limits: the first 40 busy seconds are each told, then one in four (no look is taken in a second that will not be
 * told); at most 2000 lines a
 * process in one boot; the first three seconds after the library is loaded are not looked at.  The kernel takes the
 * lines under their own prefix and budget (PONG SAMPLE <process>[pid]: Pong Sample: v263: ...).
 *
 * Needs libSystem and libobjc only.  Host test: hosttest/run.sh (compiled with PONG_SAMPLE_HOSTTEST: the lines go
 * to the error output; stand-ins of NSNotificationCenter, of the keyboard's window, host view and layout star).
 */
#include <CoreGraphics/CoreGraphics.h>
#include <dispatch/dispatch.h>
#include <errno.h>
#include <dlfcn.h>
#include <inttypes.h>
#include <mach/arm/thread_status.h>
#include <mach/mach.h>
#include <mach-o/dyld.h>
#include <mach-o/loader.h>
#include <objc/message.h>
#include <objc/objc-exception.h>
#include <objc/objc-auto.h>
#include <objc/runtime.h>
#include <os/lock.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>

#define SAMPLE_PREFIX "Pong Sample: v263: "
#define SAMPLE_THREADS 160      /* the threads a process may have for every one to be followed */
#define SAMPLE_FRAMES 44        /* frame records of one stack */
#define SAMPLE_TOP 4            /* the busiest threads of a second */
#define SAMPLE_LINES 2000       /* lines a process may report in one boot */
#define SAMPLE_ROOM (1 + SAMPLE_TOP * 8)   /* lines one sample needs at most */
#define SAMPLE_THRESHOLD_MS 200 /* a second in which the process used this much is looked at */
/* v268: what asks for frames while nobody touches the phone.  The desktop made ten frames a second while it was untouched on
 * v266 and v267 (backboardd a tenth of a second of processor time a second, the kernel as much), and no line says what asks
 * for them.  In backboardd and SpringBoard a second under the threshold that used this much is looked at like a busy one:
 * twelve such seconds in each, not before this many seconds since the library was loaded (the start of the system is
 * busy in both without anybody touching the phone), and never two in a row (every one costs lines of the process).
 * The line of such a sample says "(a second with 10 ms or more)". */
#define SAMPLE_IDLE_MS 10
#define SAMPLE_IDLE_SECONDS 12
#define SAMPLE_IDLE_AFTER_MS 150000
static bool idle_on;                                   /* set at the start: backboardd and SpringBoard */
static unsigned idle_left = SAMPLE_IDLE_SECONDS;       /* idle seconds still to be looked at */
static bool idle_was;                                   /* the second before was an idle one looked at */
static bool switcher_on;                                /* v269: the switcher of the globe is wrapped here */
#define SAMPLE_DENSE 40         /* busy seconds each told; then one in four */
#define SAMPLE_SPARSE 4         /* busy seconds between two told ones after the dense ones */
#define SAMPLE_QUIET 8          /* quiet seconds a watch is kept through, for the next busy one */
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
static unsigned lines, samples, busy_seconds, ticks;
static thread_t main_port, self_port;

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
	/* v276: the name is turned into a MIB once; sysctlbyname looks the name up at every call */
	static int sample_diag_mib[CTL_MAXNAME];
	static size_t sample_diag_mib_len;
	if (!sample_diag_mib_len) {
		size_t size = CTL_MAXNAME;
		if (sysctlnametomib("kern.pong_diagnostic", sample_diag_mib, &size)) {
			return false;
		}
		sample_diag_mib_len = size;
	}
	(void)sysctl(sample_diag_mib, (unsigned)sample_diag_mib_len, NULL, NULL, (void *)text, length + 1);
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
	int64_t last_ms;     /* what it used in the second that ended at the last tick */
	int64_t last_user, last_system;   /* the same, the user's part and the kernel's */
	uint64_t stack_top;  /* the high end of its stack: 0 when not known */
	unsigned seen;       /* the tick that saw it last */
	bool main;
};

/* A thread watched for a second: looked at several times, every look tallied by the place it found. */
#define SAMPLE_LOOKS 16          /* looks a watched thread gets in its second */
#define SAMPLE_LOOK_TENTHS 8    /* the tenths of the second in which its watched threads are looked at */
#define SAMPLE_SITES 16          /* places a thread's looks are tallied by */
#define SAMPLE_SITE_DEPTH 4      /* innermost frames that tell one place from another */

struct site {
	uint64_t frame[SAMPLE_SITE_DEPTH];
	uint64_t stack[SAMPLE_FRAMES];
	unsigned frames;
	unsigned count;
};

struct watched {
	thread_t port;      /* a right of this library's own, let go when the second is reported */
	uint64_t id, longest_us;
	int64_t ms;           /* what it used in the second it is looked at in */
	char name[32];
	unsigned looks, site_count;
	bool main;
	bool held;            /* v263: the right of the port was taken: only then is one let go */
	struct site sites[SAMPLE_SITES];
};

static struct tracked tracked[SAMPLE_THREADS];
static unsigned tracked_count;
static struct watched watching[SAMPLE_TOP];
static unsigned watching_count;
static bool watching_told;      /* whether the second of these looks will be told */
static unsigned quiet;          /* quiet seconds since the last busy one */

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

static uint64_t
now_us(void)
{
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	return (uint64_t)now.tv_sec * 1000000 + (uint64_t)now.tv_nsec / 1000;
}

/* One frame record read straight from the thread's own stack: no call into the kernel is made while a thread is
 * stopped (v259: with a call for every record, a thread stayed stopped for a quarter of a second and more whenever
 * the call waited).  Only addresses above the stack pointer and below the high end of the stack are read, which
 * are the thread's own mapped pages. */
static bool
read_pair_in_stack(uint64_t address, uint64_t pair[2], uint64_t sp, uint64_t top)
{
	if (address < sp || address > top || top - address < 16 || (address & 15)) {
		return false;
	}
	memcpy(pair, (const void *)(uintptr_t)address, 2 * sizeof(uint64_t));
	return true;
}

/* The frames of a thread from its registers: the walk of capture(), for a thread that is not stopped. */
static unsigned
walk_frames(const arm_thread_state64_t *state, uint64_t *stack, unsigned room)
{
	unsigned frames = 0;
	/* The program counter, then the link register when the frame record at the frame pointer does not
	 * already name it: a function without a frame record of its own (a leaf, or one whose callee has none)
	 * returns to where the link register says, and the record at the frame pointer is its caller's. */
	const uint64_t sp = arm_thread_state64_get_sp(*state);
	uint64_t cursor = arm_thread_state64_get_fp(*state);
	uint64_t pair[2] = {0, 0};
	bool record = cursor >= sp && cursor - sp < SAMPLE_STACK_SPAN && !(cursor & 15) && read_pair(cursor, pair);
	const uint64_t link = frame_address(arm_thread_state64_get_lr(*state));
	stack[frames++] = frame_address(arm_thread_state64_get_pc(*state));
	if (record && link && link != pair[1] && frames < room) {
		stack[frames++] = link;
	}
	for (unsigned guard = 0; record && frames < room && guard < room; ++guard) {
		stack[frames++] = frame_address(pair[1]);
		if (pair[0] <= cursor) {
			break;
		}
		cursor = pair[0];
		record = cursor >= sp && cursor - sp < SAMPLE_STACK_SPAN && !(cursor & 15) && read_pair(cursor, pair);
	}
	return frames;
}

/* One look at a watched thread: stopped, its registers read, the frame records above them read from its own stack,
 * let run again; then (with the thread running) the place is tallied.  The stop lasts the two calls and the reads. */
static void
look(struct watched *watched)
{
	const struct tracked *known = find_tracked(watched->port);
	if (!known || !known->stack_top) {
		return;
	}
	const uint64_t began = now_us();
	if (thread_suspend(watched->port) != KERN_SUCCESS) {
		return;
	}
	arm_thread_state64_t state = {0};
	mach_msg_type_number_t words = ARM_THREAD_STATE64_COUNT;
	uint64_t stack[SAMPLE_FRAMES];
	unsigned frames = 0;
	if (thread_get_state(watched->port, ARM_THREAD_STATE64, (thread_state_t)&state, &words) == KERN_SUCCESS) {
		/* The program counter, then the link register when the frame record at the frame pointer does not
		 * already name it: a function without a frame record of its own (a leaf, or one whose callee has none)
		 * returns to where the link register says, and the record at the frame pointer is its caller's. */
		const uint64_t sp = arm_thread_state64_get_sp(state);
		uint64_t cursor = arm_thread_state64_get_fp(state);
		uint64_t pair[2] = {0, 0};
		bool record = cursor >= sp && cursor - sp < SAMPLE_STACK_SPAN && !(cursor & 15) &&
		    read_pair_in_stack(cursor, pair, sp, known->stack_top);
		const uint64_t link = frame_address(arm_thread_state64_get_lr(state));
		stack[frames++] = frame_address(arm_thread_state64_get_pc(state));
		if (record && link && link != pair[1] && frames < SAMPLE_FRAMES) {
			stack[frames++] = link;
		}
		for (unsigned guard = 0; record && frames < SAMPLE_FRAMES && guard < SAMPLE_FRAMES; ++guard) {
			stack[frames++] = frame_address(pair[1]);
			if (pair[0] <= cursor) {
				break;
			}
			cursor = pair[0];
			record = cursor >= sp && cursor - sp < SAMPLE_STACK_SPAN && !(cursor & 15) &&
			    read_pair_in_stack(cursor, pair, sp, known->stack_top);
		}
	}
	(void)thread_resume(watched->port);
	const uint64_t took = now_us() - began;
	if (took > watched->longest_us) {
		watched->longest_us = took;
	}
	if (!frames) {
		return;
	}
	watched->looks++;
	struct site *site = NULL;
	for (unsigned i = 0; i < watched->site_count && !site; ++i) {
		if (!memcmp(watched->sites[i].frame, stack, sizeof watched->sites[i].frame)) {
			site = &watched->sites[i];
		}
	}
	if (!site && watched->site_count < SAMPLE_SITES) {
		site = &watched->sites[watched->site_count++];
		memset(site, 0, sizeof *site);
		memcpy(site->frame, stack, sizeof site->frame);
	}
	if (site) {
		site->count++;
		if (!site->frames) {
			memcpy(site->stack, stack, frames * sizeof(uint64_t));
			site->frames = frames;
		}
	}
}

/* A watch kept through a quiet second: its looks start again, so that a report tells one second only. */
static void
watch_again(struct watched *watched)
{
	watched->longest_us = 0;
	watched->looks = 0;
	watched->site_count = 0;
}

/* The right a watched thread's port keeps is let go when its second is told or given up.  v263: only when a right
 * was taken (see watch), and with mach_port_deallocate, which works for a dead name as well as for a send right
 * (mach_port_mod_refs answers KERN_INVALID_RIGHT for a dead name). */
static void
unwatch(struct watched *watched)
{
	if (watched->held) {
		watched->held = false;
		(void)mach_port_deallocate(mach_task_self(), watched->port);
	}
}

/* What the thread used in the second that just ended, when it is still known: the report comes at the end of the
 * second its looks were taken in. */
static long long
report_ms(const struct watched *watched, long long *user, long long *system)
{
	const struct tracked *known = find_tracked(watched->port);
	if (user) {
		*user = known ? known->last_user : 0;
	}
	if (system) {
		*system = known ? known->last_system : 0;
	}
	return known ? known->last_ms : watched->ms;
}

/* A thread begins to be watched: a right of its port is kept until the report, and its name is taken now. */
static void
watch(thread_t port, int64_t ms)
{
	const struct tracked *known = find_tracked(port);
	if (!known || watching_count >= SAMPLE_TOP) {
		return;
	}
	struct watched *watched = &watching[watching_count];
	memset(watched, 0, sizeof *watched);
	watched->port = known->port;
	watched->ms = ms;
	/* v263: a thread can end between the listing of the threads (which saw it alive) and this watch: its port is
	 * dead then and no right can be kept.  A watch without a right is not made: until v262 it was, and its letting
	 * go then named a port that no longer was, which ends a process on iOS (EXC_GUARD, kGUARD_EXC_INVALID_NAME). */
	static unsigned ended;
	if (mach_port_mod_refs(mach_task_self(), watched->port, MACH_PORT_RIGHT_SEND, 1) != KERN_SUCCESS) {
		if (++ended < 4) {
			(void)!emit_line(SAMPLE_PREFIX "notice: a thread (id %llu) ended between the listing of the threads and its "
			    "watch: no right could be kept, and no watch is made for it (%u so far)", (unsigned long long)known->id, ended);
		}
		return;
	}
	watching_count++;
	watched->held = true;
	watched->id = known->id;
	watched->main = known->main;
	pthread_t pthread = pthread_from_mach_thread_np(watched->port);
	if (pthread) {
		(void)pthread_getname_np(pthread, watched->name, sizeof watched->name);
	}
	for (char *letter = watched->name; *letter; ++letter) {
		if ((unsigned char)*letter < 0x20 || (unsigned char)*letter > 0x7e) {
			*letter = '?';
		}
	}
}

/* The thread's second: its time, how many looks it had and how long the longest stop was, then where the looks
 * found it (a place: the innermost frames, a count for each) and the whole stack of the first place. */
static void
report_thread(const struct watched *watched, unsigned number)
{
	char line[SAMPLE_LINE], frame[168];
	/* the time said is that of the second the looks were taken in (the one before the second that has just ended):
	 * the user's part and the kernel's are told apart (v261) */
	long long user_ms, system_ms;
	const long long ms = report_ms(watched, &user_ms, &system_ms);
	int length = snprintf(line, sizeof line, SAMPLE_PREFIX "  thread %u: id %llu%s name=%.24s %lldms in the second looked at "
	    "(user %lld, system %lld): %u looks (the thread was stopped for at most %llu us at a time): ", number,
	    (unsigned long long)watched->id, watched->main ? " (main)" : "", watched->name[0] ? watched->name : "-", ms, user_ms,
	    system_ms, watched->looks, (unsigned long long)watched->longest_us);
	if (!watched->looks) {
		(void)!emit_line("%s(no look could read its stack)", line);
		return;
	}
	/* the places by their count */
	const struct site *order[SAMPLE_SITES];
	for (unsigned i = 0; i < watched->site_count; ++i) {
		order[i] = &watched->sites[i];
	}
	for (unsigned i = 1; i < watched->site_count; ++i) {
		for (unsigned j = i; j > 0 && order[j - 1]->count < order[j]->count; --j) {
			const struct site *higher = order[j - 1];
			order[j - 1] = order[j];
			order[j] = higher;
		}
	}
	bool shown = false;
	for (unsigned i = 0; i < watched->site_count; ++i) {
		const struct site *site = order[i];
		int place = 0;
		char text[SAMPLE_LINE / 2];
		place += snprintf(text + place, sizeof text - (size_t)place, "%ux ", site->count);
		for (unsigned n = 0; n < SAMPLE_SITE_DEPTH && site->frame[n] && (size_t)place < sizeof text; ++n) {
			describe(site->frame[n], frame, sizeof frame);
			place += snprintf(text + place, sizeof text - (size_t)place, "%s%s", n ? " <- " : "", frame);
		}
		if ((size_t)length + strlen(text) + 4 + (shown ? 2 : 0) >= sizeof line) {
			break;
		}
		length += snprintf(line + length, sizeof line - (size_t)length, "%s%s", shown ? "; " : "", text);
		shown = true;
	}
	(void)!emit_line("%s", line);
	if (!watched->looks) {
		return;
	}
	const struct site *first = order[0];
	length = snprintf(line, sizeof line, SAMPLE_PREFIX "  thread %u: stack of the first place:", number);
	unsigned part = 0;
	for (unsigned i = 0; i < first->frames && length > 0 && (size_t)length < sizeof line; ++i) {
		describe(first->stack[i], frame, sizeof frame);
		if ((size_t)length + strlen(frame) + 2 >= sizeof line) {
			(void)!emit(line);
			length = snprintf(line, sizeof line, SAMPLE_PREFIX "    +%u:", ++part);
		}
		length += snprintf(line + length, sizeof line - (size_t)length, " %s", frame);
	}
	if (length > 0 && (size_t)length < sizeof line && !first->frames) {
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
	struct { thread_t port; int64_t ms; } hottest[SAMPLE_TOP];
	memset(hottest, 0, sizeof hottest);

	for (mach_msg_type_number_t i = 0; i < count; ++i) {
		const thread_t thread = list[i];
		if (thread == self_port) {
			/* never this library's own thread: one that suspends itself stays suspended (v258) */
			(void)mach_port_deallocate(mach_task_self(), thread);
			continue;
		}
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
			/* the high end of its stack, read from its own pthread: the frames are read straight from it */
			pthread_t pthread = pthread_from_mach_thread_np(thread);
			if (pthread) {
				slot->stack_top = (uint64_t)pthread_get_stackaddr_np(pthread);
			}
		}
		int64_t used = 0;
		if (slot) {
			/* a thread seen for the first time has used nothing since the last look (v256: its whole life was counted */
			/* before, so the first sample of a process said 2858 ms "in the last second") */
			const int64_t used_user = fresh ? 0 : user - slot->user_ms, used_system = fresh ? 0 : system - slot->system_ms;
			used = used_user + used_system;
			if (used < 0) {
				used = 0;
			}
			slot->user_ms = user;
			slot->system_ms = system;
			slot->last_ms = used;
			slot->last_user = used_user > 0 ? used_user : 0;
			slot->last_system = used_system > 0 ? used_system : 0;
			slot->seen = number;
		}
		if (!fresh) {
			(void)mach_port_deallocate(mach_task_self(), thread);
		}
		total += used;
		for (unsigned k = 0; k < SAMPLE_TOP; ++k) {
			if (used > 0 && (!hottest[k].port || used > hottest[k].ms)) {
				for (unsigned j = SAMPLE_TOP - 1; j > k; --j) {
					hottest[j] = hottest[j - 1];
				}
				memset(&hottest[k], 0, sizeof hottest[k]);
				hottest[k].port = thread;
				hottest[k].ms = used;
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

	const bool busy = total >= SAMPLE_THRESHOLD_MS;
	const bool idle = !busy && idle_on && total >= SAMPLE_IDLE_MS && now_ms() - started_ms >= SAMPLE_IDLE_AFTER_MS &&
	    !idle_was && __atomic_load_n(&idle_left, __ATOMIC_RELAXED) > 0;
	idle_was = idle;
	/* The looks of the second that ended are told now when this second is a busy one and the watch was made for a
	 * second that would be told.  A watch is kept through quiet seconds (at most SAMPLE_QUIET of them) so that no
	 * look of the next busy second is lost, and its counts start again at every tick: a report tells one second.
	 * A thread that was watched keeps a right of its port until it is told or given up. */
	if (busy || idle || quiet >= SAMPLE_QUIET) {
		if ((busy || idle) && watching_told && watching_count && __atomic_load_n(&lines, __ATOMIC_RELAXED) + SAMPLE_ROOM <= SAMPLE_LINES) {
			samples++;
			if (emit_line(SAMPLE_PREFIX "t=%llums: %lldms of processor time in the last second, %u threads; sample %u "
			    "(a second with %d ms or more)", (unsigned long long)(now_ms() - started_ms), (long long)total, count,
			    samples, busy ? SAMPLE_THRESHOLD_MS : SAMPLE_IDLE_MS)) {
				for (unsigned k = 0; k < watching_count; ++k) {
					report_thread(&watching[k], k + 1);
				}
			}
		}
		for (unsigned k = 0; k < watching_count; ++k) {
			unwatch(&watching[k]);
		}
		watching_count = 0;
		quiet = 0;
	} else {
		quiet++;
		for (unsigned k = 0; k < watching_count; ++k) {
			watch_again(&watching[k]);
		}
	}
	if (!busy) {
		if (idle) {
			/* v268: this idle second is told, and every thread that used a millisecond is looked at in the next one */
			(void)__atomic_fetch_sub(&idle_left, 1, __ATOMIC_RELAXED);
			watching_told = true;
			for (unsigned k = 0; k < SAMPLE_TOP; ++k) {
				if (hottest[k].ms >= 1) {
					watch(hottest[k].port, hottest[k].ms);
				}
			}
		}
		return;
	}
	busy_seconds++;
	/* The busiest threads of this second are watched in the next one.  The first SAMPLE_DENSE busy seconds are
	 * told, then one in SAMPLE_SPARSE: no look is taken in a second that will not be told, none once the lines of
	 * the process are used up (every look stops a thread for a moment). */
	watching_told = busy_seconds + 1 <= SAMPLE_DENSE || (busy_seconds + 1) % SAMPLE_SPARSE == 0;
	if (watching_told) {
		for (unsigned k = 0; k < SAMPLE_TOP; ++k) {
			if (hottest[k].ms >= 8) {
				watch(hottest[k].port, hottest[k].ms);
			}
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
static SEL sel_locationInView;            /* v274: where the touch is in the star */
static SEL sel_inputModes, sel_addObject; /* v274: the list of the switcher's view (the HUD's switcher), and a word to add to it */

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


/* ---------------------------------------------------------------- the end of the process: an abort */
/* Why (the logs of v254 to v257, 2026-11-30): Notes and Settings died by an abort twenty-two times and no report of
 * CrashReporter said from where (its reports of this phone are written for a fault, a watchdog or a jetsam); Notes
 * went on dying in the background with v257, twice, without a report.  So a process says its own last words: a
 * handler of SIGABRT reads the registers it is handed and the frame records above them, and a handler of uncaught
 * exceptions the exception's name, reason and call stack, every frame by its place in its image ("Image+0x1234", as
 * the samples name them); then the death goes on as it would have.  Nothing here waits for a lock: the image is found
 * in the list of dyld and its load commands, not with dladdr. */

#define ABORT_FRAMES 44

static objc_uncaught_exception_handler uncaught_previous;
/* "Image+0x1234" of an address: the image of the list of dyld one of whose segments holds it.  The load commands
 * keep the addresses of the file: the image's slide (where its header lies minus where its text says) is added.  A
 * segment counts only when it has file contents: in the shared cache the link-edit segment of an image is the whole
 * region's, so an image cannot be taken as everything below its end. */
static bool
place_of(uint64_t address, char *out, size_t capacity)
{
	const uint32_t count = _dyld_image_count();
	for (uint32_t i = 0; i < count; ++i) {
		const struct mach_header_64 *header = (const struct mach_header_64 *)_dyld_get_image_header(i);
		if (!header || header->magic != MH_MAGIC_64 || (uint64_t)header > address) {
			continue;
		}
		/* the slide is where the header lies minus where its __TEXT segment says it lies */
		const uint8_t *at = (const uint8_t *)(header + 1);
		uint64_t text = 0;
		for (uint32_t n = 0; n < header->ncmds && !text; ++n) {
			const struct load_command *command = (const struct load_command *)at;
			if (command->cmdsize < (int32_t)sizeof *command) {
				break;
			}
			if (command->cmd == LC_SEGMENT_64 && !memcmp(((const struct segment_command_64 *)command)->segname, "__TEXT", 7)) {
				text = ((const struct segment_command_64 *)command)->vmaddr;
			}
			at += command->cmdsize;
		}
		const uint64_t slide = text ? (uint64_t)header - text : 0;
		bool inside = false;
		at = (const uint8_t *)(header + 1);
		for (uint32_t n = 0; n < header->ncmds && !inside; ++n) {
			const struct load_command *command = (const struct load_command *)at;
			if (command->cmdsize < (int32_t)sizeof *command) {
				break;
			}
			if (command->cmd == LC_SEGMENT_64) {
				const struct segment_command_64 *segment = (const struct segment_command_64 *)command;
				if (segment->filesize) {
					const uint64_t start = segment->vmaddr + slide;
					if (start <= address && address - start < segment->vmsize) {
						inside = true;
					}
				}
			}
			at += command->cmdsize;
		}
		if (inside) {
			const char *path = _dyld_get_image_name(i);
			snprintf(out, capacity, "%.40s+0x%" PRIx64, path ? base_name(path) : "?", address - (uint64_t)header);
			return true;
		}
	}
	snprintf(out, capacity, "%" PRIx64, address);
	return false;
}

/* Frames as lines: the first continues the given start of a line, the others begin with the given indent. */
static void
report_frames(const char *start, const char *indent, const uint64_t *stack, unsigned frames)
{
	char line[SAMPLE_LINE], frame[168];
	int length = snprintf(line, sizeof line, "%s", start);
	unsigned part = 0;
	for (unsigned i = 0; i < frames && length > 0 && (size_t)length < sizeof line; ++i) {
		(void)!place_of(stack[i], frame, sizeof frame);
		if ((size_t)length + strlen(frame) + 2 >= sizeof line) {
			(void)!emit(line);
			length = snprintf(line, sizeof line, "%s+%u:", indent, ++part);
		}
		length += snprintf(line + length, sizeof line - (size_t)length, " %s", frame);
	}
	if (length > 0) {
		(void)!emit(line);
	}
}

static void
abort_handler(int signal_number, __unused siginfo_t *info, void *context)
{
	static volatile unsigned inside;
	if (__atomic_exchange_n(&inside, 1, __ATOMIC_ACQ_REL)) {
		return;
	}
	arm_thread_state64_t registers;
	memcpy(&registers, &((const ucontext_t *)context)->uc_mcontext->__ss, sizeof registers);
	uint64_t stack[ABORT_FRAMES];
	const unsigned frames = walk_frames(&registers, stack, ABORT_FRAMES);
	char start[160];
	snprintf(start, sizeof start, SAMPLE_PREFIX "abort: signal %d; the frames of this thread, innermost first:", signal_number);
	report_frames(start, SAMPLE_PREFIX "abort:   ", stack, frames);
	/* the death goes on as it would have: the default action, given again */
	struct sigaction action;
	memset(&action, 0, sizeof action);
	action.sa_handler = SIG_DFL;
	(void)sigaction(signal_number, &action, NULL);
	sigset_t set;
	sigemptyset(&set);
	(void)sigprocmask(SIG_SETMASK, &set, NULL);
	raise(signal_number);
	__atomic_store_n(&inside, 0, __ATOMIC_RELEASE);
}

/* The letters of a string as the kernel's channel takes them: one byte for a letter of the lower code page only, a
 * letter outside it as an escape (\xHH, one escape for a byte).  Returns the length written. */
static size_t
escaped(const char *letters, char *out, size_t size)
{
	size_t at = 0;
	if (letters) {
		for (size_t i = 0; letters[i] && at + 5 <= size; ++i) {
			const unsigned char letter = (unsigned char)letters[i];
			if (letter < 0x20 || letter > 0x7e) {
				at += (size_t)snprintf(out + at, size - at, "\\x%02x", letter);
			} else {
				out[at++] = (char)letter;
			}
		}
	}
	out[at] = 0;
	return at;
}

/* Appends text to a line that has `used` bytes: never past its end.  Returns the new length. */
static size_t
put(char *line, size_t size, size_t used, const char *text)
{
	if (!text || !*text) {
		return used;
	}
	if (used >= size) {
		return size - 1;
	}
	const size_t room = size - 1 - used, length = strlen(text);
	memcpy(line + used, text, length < room ? length : room);
	used += length < room ? length : room;
	line[used] = 0;
	return used;
}

/* v273: the lines of an abort use it before the tracer's own reads (it is defined with them, below) */
static bool key_answers(id object, SEL getter);

/* v273: whether `object` is of the class named (isKindOfClass:, which the object answers itself).  A value of a
 * userInfo is read as an error only when it is an NSError: until v272 anything that answered domain and code was,
 * and the answer to domain was read as a string whatever it was. */
static bool
of_class(id object, const char *class_name)
{
	const Class wanted = (Class)objc_getClass(class_name);
	const SEL is_kind = sel_registerName("isKindOfClass:");
	return object && wanted && class_respondsToSelector(object_getClass(object), is_kind) &&
	    ((BOOL (*)(id, SEL, Class))objc_msgSend)(object, is_kind, wanted);
}

/* The letters of the string that `object` answers to `tell` (domain, localizedDescription, description, ...), or a
 * null pointer when there is none.  The answer is an object: its letters are read only through UTF8String.
 * v273: an object that does not answer `tell`, or that answers anything but a string, gives nothing.  An exception
 * thrown in the handler of one is thrown where nothing catches it: the process would end without a line. */
static const char *
letters_of(id object, SEL tell)
{
	if (!key_answers(object, tell)) {
		return NULL;
	}
	const id string = ((id (*)(id, SEL))objc_msgSend)(object, tell);
	return key_answers(string, sel_UTF8String) ? ((const char *(*)(id, SEL))objc_msgSend)(string, sel_UTF8String) : NULL;
}

/* v271: what an exception carries beside its name and its reason.  Notes ended at every start of v268 and v269 by
 * an exception whose reason is one sentence ("the data could not be written because its format is incorrect"): the
 * error under it, in the userInfo, names the domain, the code and the debug description.  At most three lines; an own
 * autorelease pool, for the handler may run on a thread that has none.
 * v273: nothing here sends a message the object may not answer, so nothing here throws (until v272 the keys were
 * sorted by compare:, which a key may not answer; the userInfo was asked for allKeys though it may be no dictionary;
 * and the last line came after three, so four were written).  The entries are put in the order of their keys' letters
 * by this library itself; what is not written is counted in the last line. */
#define USERINFO_KEYS 60         /* the most entries of one userInfo that are read */
#define USERINFO_LINES 3         /* the lines one userInfo is given */

/* One entry of a userInfo: its key, its value and the letters of the key, for the order. */
struct userinfo_entry {
	id key, value;
	const char *text;
};

/* The value of the entry of `dictionary` whose key says `name`, or nil. */
static id
entry_of(id dictionary, const char *name, SEL all_keys, SEL object_for, SEL plain)
{
	if (!key_answers(dictionary, all_keys) || !key_answers(dictionary, object_for)) {
		return nil;
	}
	const id keys = ((id (*)(id, SEL))objc_msgSend)(dictionary, all_keys);
	if (!key_answers(keys, sel_count) || !key_answers(keys, sel_objectAtIndex)) {
		return nil;
	}
	for (unsigned i = 0; i < count_of(keys); ++i) {
		const id key = object_at(keys, i);
		const char *letters = letters_of(key, plain);
		if (letters && !strcmp(letters, name)) {
			return ((id (*)(id, SEL, id))objc_msgSend)(dictionary, object_for, key);
		}
	}
	return nil;
}

/* Appends to `out` what an NSError says: its domain, its code, its description, its reason, its debug description
 * and the error under it.  Returns the new length. */
static size_t
put_error(char *out, size_t size, size_t used, id error, SEL all_keys, SEL object_for, SEL plain)
{
	const SEL domain = sel_registerName("domain"), code = sel_registerName("code");
	const SEL user_info = sel_registerName("userInfo");
	char piece[320], number[64];
	(void)escaped(letters_of(error, domain), piece, sizeof piece);
	used = put(out, size, used, "Error Domain=");
	used = put(out, size, used, piece);
	if (key_answers(error, code)) {
		(void)snprintf(number, sizeof number, " Code=%ld", ((long (*)(id, SEL))objc_msgSend)(error, code));
		used = put(out, size, used, number);
	}
	static const char *const names[2] = {"; description: ", "; reason: "};
	const SEL tells[2] = {sel_registerName("localizedDescription"), sel_registerName("localizedFailureReason")};
	for (unsigned k = 0; k < 2; ++k) {
		(void)escaped(letters_of(error, tells[k]), piece, sizeof piece);
		if (piece[0]) {
			used = put(out, size, used, names[k]);
			used = put(out, size, used, piece);
		}
	}
	const id inner = key_answers(error, user_info) ? ((id (*)(id, SEL))objc_msgSend)(error, user_info) : nil;
	(void)escaped(letters_of(entry_of(inner, "NSDebugDescription", all_keys, object_for, plain), plain), piece, sizeof piece);
	if (piece[0]) {
		used = put(out, size, used, "; NSDebugDescription: ");
		used = put(out, size, used, piece);
	}
	const id under = entry_of(inner, "NSUnderlyingErrorKey", all_keys, object_for, plain);
	if (of_class(under, "NSError")) {
		(void)escaped(letters_of(under, domain), piece, sizeof piece);
		used = put(out, size, used, "; under it: Error Domain=");
		used = put(out, size, used, piece);
		if (key_answers(under, code)) {
			(void)snprintf(number, sizeof number, " Code=%ld", ((long (*)(id, SEL))objc_msgSend)(under, code));
			used = put(out, size, used, number);
		}
	}
	return used;
}

static void
userinfo_lines(id exception)
{
	const SEL plain = sel_registerName("description"), object_for = sel_registerName("objectForKey:");
	const SEL user_info = sel_registerName("userInfo"), all_keys = sel_registerName("allKeys");
	if (!key_answers(exception, user_info)) {
		return;
	}
	const id info = ((id (*)(id, SEL))objc_msgSend)(exception, user_info);
	if (!key_answers(info, all_keys) || !key_answers(info, object_for)) {
		return;
	}
	const id keys = ((id (*)(id, SEL))objc_msgSend)(info, all_keys);
	if (!key_answers(keys, sel_count) || !key_answers(keys, sel_objectAtIndex)) {
		return;
	}
	const unsigned whole = count_of(keys);
	struct userinfo_entry entries[USERINFO_KEYS];
	unsigned count = 0;
	for (unsigned i = 0; i < whole && count < USERINFO_KEYS; ++i) {
		entries[count].key = object_at(keys, i);
		entries[count].value = ((id (*)(id, SEL, id))objc_msgSend)(info, object_for, entries[count].key);
		entries[count].text = letters_of(entries[count].key, plain);
		++count;
	}
	/* The order of the keys' letters (the same exception gives the same lines); a key without letters comes after
	 * every key with letters: it does not move, and every key with letters moves past it (v273: the first forms of this
	 * sort put such a key at the front, or left it where the dictionary had enumerated it). */
	for (unsigned i = 1; i < count; ++i) {
		const struct userinfo_entry one = entries[i];
		unsigned j = i;
		for (; j > 0; j--) {
			const char *before = entries[j - 1].text;
			if (!one.text || (before && strcmp(before, one.text) <= 0)) {
				break;
			}
			entries[j] = entries[j - 1];
		}
		entries[j] = one;
	}

	static const char *const starts[USERINFO_LINES] = {SAMPLE_PREFIX "abort: the exception's userInfo: ", SAMPLE_PREFIX "abort:   "};
	char line[900], entry_text[640], piece[320], number[64];
	unsigned lines = 0;             /* the lines written so far: the next is the one after them */
	size_t used = put(line, sizeof line, 0, starts[0]);
	bool any = false;
	unsigned i = 0;
	for (; i < count; ++i) {
		size_t written = 0;
		if (entries[i].text) {
			/* the letters it was ordered by (a description asked twice may not be the same) */
			(void)escaped(entries[i].text, piece, sizeof piece);
			written = put(entry_text, sizeof entry_text, 0, piece);
		} else {
			/* a key without letters: its class, escaped as every other text is */
			const char *class_name = class_getName(object_getClass(entries[i].key));
			char name_text[136];
			(void)escaped(class_name ? class_name : "?", name_text, sizeof name_text);
			(void)snprintf(piece, sizeof piece, "<%.120s>", name_text);
			written = put(entry_text, sizeof entry_text, 0, piece);
		}
		written = put(entry_text, sizeof entry_text, written, " = ");
		if (of_class(entries[i].value, "NSError")) {
			written = put_error(entry_text, sizeof entry_text, written, entries[i].value, all_keys, object_for, plain);
		} else {
			(void)escaped(letters_of(entries[i].value, plain), piece, sizeof piece);
			written = put(entry_text, sizeof entry_text, written, piece);
		}
		/* a line of the channel is at most 1000 bytes: an entry that does not fit begins a new line, until the last
		 * line; there the entry and those after it are counted */
		if (any && used + written + 48 > sizeof line) {
			if (lines + 1 >= USERINFO_LINES) {
				break;
			}
			(void)!emit_line("%.*s", (int)used, line);
			++lines;
			used = put(line, sizeof line, 0, starts[1]);
			any = false;
		}
		if (any) {
			used = put(line, sizeof line, used, "; ");
		}
		used = put(line, sizeof line, used, entry_text);
		any = true;
	}
	const unsigned not_written = whole - i;
	if (not_written) {
		(void)snprintf(number, sizeof number, "; %u more not written", not_written);
		used = put(line, sizeof line, used, number);
		any = true;
	}
	if (any) {
		(void)!emit_line("%.*s", (int)used, line);
	}
}

static void
report_user_info(id exception)
{
	const SEL alloc = sel_registerName("alloc"), init = sel_registerName("init"), drain = sel_registerName("drain");
	const id pools = (id)objc_getClass("NSAutoreleasePool");
	const id pool = ((id (*)(id, SEL))objc_msgSend)(((id (*)(id, SEL))objc_msgSend)(pools, alloc), init);
	userinfo_lines(exception);
	((void (*)(id, SEL))objc_msgSend)(pool, drain);
}

static void
uncaught_handler(id exception)
{
	char start[1000], name_text[264], reason_text[704];
	const char *name = NULL, *reason = NULL;
	/* v273: anything can be thrown, not only an exception: an object without a name is said by its class and its
	 * description, and no message is sent that the object may not answer.  The name (and the class) is written as
	 * every other text is, a byte outside the lower code page as an escape: the kernel would make it a '?'. */
	const char *letters = letters_of(exception, sel_registerName("name"));
	if (!letters && exception) {
		letters = class_getName(object_getClass(exception));
	}
	if (letters) {
		/* at most sixty bytes of it, never cut in the middle of a letter of more than one byte */
		char cut[64];
		size_t at = 0;
		while (letters[at] && at < 60) {
			++at;
		}
		while (at > 0 && ((unsigned char)letters[at] & 0xc0) == 0x80) {
			--at;
		}
		memcpy(cut, letters, at);
		cut[at] = 0;
		(void)escaped(cut, name_text, sizeof name_text);
		name = name_text;
	}
	letters = letters_of(exception, sel_registerName("reason"));
	if (letters) {
		/* the kernel's channel takes one byte for a letter of the lower code page only: a reason in Chinese
		 * (that of Notes in v258) is written as \xHH, one escape for a byte */
		(void)escaped(letters, reason_text, sizeof reason_text);
		reason = reason_text;
	} else {
		letters = letters_of(exception, sel_registerName("description"));
		if (letters) {
			(void)escaped(letters, reason_text, sizeof reason_text);
			reason = reason_text;
		}
	}
	/* the reason takes what is left of the line, at most its seven hundred bytes */
	const int head = snprintf(NULL, 0, SAMPLE_PREFIX "abort: an exception was not caught: %s: ", name ? name : "?");
	int room = head > 0 ? (int)sizeof start - 1 - head - (int)strlen("; its call stack, innermost first:") : 0;
	if (room > 700) {
		room = 700;
	}
	snprintf(start, sizeof start, SAMPLE_PREFIX "abort: an exception was not caught: %s: %.*s; its call stack, innermost first:",
	    name ? name : "?", room, reason ? reason : "?");
	uint64_t stack[ABORT_FRAMES];
	unsigned frames = 0;
	const SEL number_value = sel_registerName("unsignedLongValue"), addresses_of = sel_registerName("callStackReturnAddresses");
	const id addresses = key_answers(exception, addresses_of) ? ((id (*)(id, SEL))objc_msgSend)(exception, addresses_of) : nil;
	const unsigned count = key_answers(addresses, sel_count) ? count_of(addresses) : 0;
	for (unsigned i = 0; i < count && frames < ABORT_FRAMES; ++i) {
		const id one = key_answers(addresses, sel_objectAtIndex) ? object_at(addresses, i) : nil;
		if (key_answers(one, number_value)) {
			stack[frames++] = (uint64_t)((unsigned long (*)(id, SEL))objc_msgSend)(one, number_value);
		}
	}
	report_frames(start, SAMPLE_PREFIX "abort:   ", stack, frames);
	report_user_info(exception);
	if (uncaught_previous) {
		uncaught_previous(exception);
	}
}

/* The handler of SIGABRT is set when the library is loaded.  The handler of uncaught exceptions is chained over
 * whatever holds that place later: UIKit takes it when the application starts, and a chain made before that would be
 * lost.  So it is set again in the first seconds (setting it gives back the handler it replaces), and it keeps the
 * first handler of another that it found. */
static void
abort_chain(void)
{
	objc_uncaught_exception_handler replaced = objc_setUncaughtExceptionHandler(uncaught_handler);
	if (replaced != uncaught_handler && replaced) {
		uncaught_previous = replaced;
	}
}

static void
abort_install(void)
{
	struct sigaction action;
	memset(&action, 0, sizeof action);
	action.sa_flags = SA_SIGINFO;
	action.sa_sigaction = abort_handler;
	(void)sigaction(SIGABRT, &action, NULL);
	abort_chain();
	(void)!emit_line(SAMPLE_PREFIX "an abort of this process will say its frames (a handler of SIGABRT; one of uncaught "
	    "exceptions is chained over the handler in place)");
}

/* ---------------------------------------------------------------- the keyboard, in the application that shows it */
/* The system keyboard is laid out, drawn and touched in the process of the application that shows it: the stacks of
 * v258 have MobileNotes itself in -[UIKeyboardLayoutStar touchDown:executionContext:], and the application's own
 * window holds the hierarchy (UIRemoteKeyboardWindow > UIInputSetContainerView > UIInputSetHostView > _UIKBCompatInputView
 * > UIKeyboardAutomatic > the star).  InputUI, where the tracer of v258 sat, has no star: its lines never came.  With
 * v258 the passive report of the host view measured the keyboard: in a window 480 points wide the keyboard's view is
 * 414 points wide, at x = 33 (centred) and later at x = 0, which is the drifting the user sees.  So in Notes, Settings,
 * Reminders and Freeform eight methods are wrapped and, after UIKit's own work, what UIKit made is read: the traits
 * of the screen when they are made for a keyboard, the size UIKit computes for an input mode, the input mode the star
 * is shown with, the frames of the views and the views below the star, the name of the keyplane before and after a
 * change, and the key each hit test finds.  The reference size of the screen is asked of GraphicsServices and
 * MobileGestalt once, never of UIKit: the look of v254 asked UIKit for the application, its windows and the screen
 * and every process in which it began died. */
#define TRACE_REPORTS 10        /* layout reports the process may make */
#define TRACE_CHANGES 40        /* keyplane changes reported */
#define TRACE_HITS 60           /* keys reported as hit */
#define TRACE_SIZES 40          /* sizes and traits reported (v262: 40, for the input modes of the Chinese keyboard; 6 before) */
#define TRACE_MODES 40          /* asks for the next input mode that are reported (v262: the globe) */
#define TRACE_NAMES 60          /* keyplanes the star is asked for that are reported */
#define TRACE_BELOW 10          /* views below the star, and below its keyplane view, that are written out */
#define TRACE_SWITCHER_LISTS 24 /* v274: lines of the switcher's lists made whole (and of those left as UIKit made them) */

static SEL sel_superview, sel_window, sel_keyplaneName, sel_keyboardName, sel_currentKeyplaneView, sel_displayString,
    sel_initialPoint, sel_fingerID, sel_size, sel_sizeDidChange, sel_selfSizingChanged, sel_keyboardWidth, sel_idiom,
    sel_orientation, sel_isSplit, sel_isFloating, sel_isLinear, sel_identifier, sel_identifierWithLayouts, sel_responds;
static SEL sel_length, sel_bytes, sel_objectForKey, sel_longLong, sel_doubleValue;
static SEL sel_currentInputMode, sel_enabledInputModeIdentifiers, sel_activeInputModes,
    sel_activeUserSelectableInputModeIdentifiers, sel_lastUsedInputMode, sel_nextInputModeToUse;
static void (*star_layout_original)(id, SEL);
static void (*star_show_original)(id, SEL, id, id, id, id, id);
static void (*star_reload_original)(id, SEL, id, id, id);
static void (*star_change_original)(id, SEL, id);
static void (*star_did_change_original)(id, SEL, id);
static id (*star_hit_original)(id, SEL, id);
static id (*traits_init_original)(id, SEL, id, long long, bool, bool);
static CGSize (*star_size_original)(id, SEL, id, id, long long);
static CGSize (*default_size_original)(id, SEL, long long);
static intptr_t (*set_name_original)(id, SEL, id);
static id (*next_mode_original)(id, SEL, id, bool, signed char);
static double screen_points = -1;   /* the width of the screen in points as MobileGestalt gives it; -1 until asked */
static char process_name[64];      /* the process, for the line of the costs */
static const char *mode_text(id mode, char *out, size_t capacity);

static CGRect
rect_of_view(id object, SEL getter)
{
	return ((CGRect (*)(id, SEL))objc_msgSend)(object, getter);
}

static id
object_of_view(id object, SEL getter)
{
	return ((id (*)(id, SEL))objc_msgSend)(object, getter);
}

static long long
number_of_view(id object, SEL getter)
{
	return ((long long (*)(id, SEL))objc_msgSend)(object, getter);
}

static bool
flag_of_view(id object, SEL getter)
{
	/* a BOOL is one byte in the register it comes back in */
	const unsigned char flag = ((unsigned char (*)(id, SEL))objc_msgSend)(object, getter);
	return flag != 0;
}

/* An object this library was given or made is let go with the pool of the thread. */
static __attribute__((unused)) void
autorelease_of(id object)
{
	if (object) {
		((void (*)(id, SEL))objc_msgSend)(object, sel_registerName("autorelease"));
	}
}

/* The name of an object as text for a line (UTF-8), or "-" when there is none. */
static const char *
text_of(id object, char *out, size_t capacity)
{
	out[0] = 0;
	if (object) {
		const char *text = ((const char *(*)(id, SEL))objc_msgSend)(object, sel_UTF8String);
		if (text) {
			(void)snprintf(out, capacity, "%.90s", text);
		}
	}
	for (char *letter = out; *letter; ++letter) {
		if ((unsigned char)*letter < 0x20 || (unsigned char)*letter > 0x7e) {
			*letter = '?';
		}
	}
	return out;
}

/* Every read of the tracer asks the object first: these are Apple's objects, and a selector one does not know
 * would end the process.  A read that is not answered gives nil, -1 or an empty rectangle. */
static bool
key_answers(id object, SEL getter)
{
	return object && ((BOOL (*)(id, SEL, SEL))objc_msgSend)(object, sel_responds, getter);
}

static id
key_give(id object, SEL getter)
{
	return key_answers(object, getter) ? object_of_view(object, getter) : nil;
}

static const char *
key_text(id object, char *out, size_t capacity)
{
	return text_of(key_answers(object, sel_UTF8String) ? object : nil, out, capacity);
}

static long long
key_number(id object, SEL getter)
{
	return key_answers(object, getter) ? number_of_view(object, getter) : -1;
}

static int
key_flag(id object, SEL getter)
{
	return key_answers(object, getter) ? (flag_of_view(object, getter) ? 1 : 0) : -1;
}

static double
key_double(id object, SEL getter)
{
	return key_answers(object, getter) ? ((double (*)(id, SEL))objc_msgSend)(object, getter) : -1.0;
}

static CGRect
key_rect(id object, SEL getter)
{
	if (!key_answers(object, getter)) {
		const CGRect empty = {{0, 0}, {0, 0}};
		return empty;
	}
	return rect_of_view(object, getter);
}

static CGSize
key_size(id object, SEL getter)
{
	if (!key_answers(object, getter)) {
		const CGSize empty = {0, 0};
		return empty;
	}
	return ((CGSize (*)(id, SEL))objc_msgSend)(object, getter);
}

static CGPoint
key_point(id object, SEL getter)
{
	if (!key_answers(object, getter)) {
		const CGPoint empty = {0, 0};
		return empty;
	}
	return ((CGPoint (*)(id, SEL))objc_msgSend)(object, getter);
}

/* What the screen is to GraphicsServices and to MobileGestalt in this process: asked once, after the first line
 * that has to do with the keyboard.  (In v259 this question came first, and it ended Notes, Settings and Reminders
 * nine times: the canvas sizes come as data and a `count` was sent to them.)  GraphicsServices gives the keyboard its
 * reference size; it computes it from the answers of MobileGestalt ("screen-dimensions", "main-screen-scale",
 * "MainScreenCanvasSizes").  Every answer is read through the guarded readers: these are Apple's objects, and
 * their classes are not what one expects.  The answers are used as they come, autoreleased by their maker: an
 * `autorelease` sent to the result of a factory breaks the pool it is in (the pool releases an object that is gone:
 * tried on this Mac), and that alone would have ended the process on the phone as well. */
static void
read_answers(void *(*copy_answer)(void *), void *(*string_create)(void *, const char *, uint32_t))
{
	id pool = objc_autoreleasePoolPush();
	id questions[5];
	for (unsigned i = 0; i < 5; ++i) {
		questions[i] = string_create(NULL, (const char *const[]){"screen-dimensions", "main-screen-width",
		    "main-screen-height", "main-screen-scale", "MainScreenCanvasSizes"}[i], 0x08000100u);
		autorelease_of(questions[i]);
	}
	long long width = -1, height = -1;
	const id dimensions = copy_answer(questions[0]);
	if (key_answers(dimensions, sel_objectForKey)) {
		const id w = ((id (*)(id, SEL, id))objc_msgSend)(dimensions, sel_objectForKey, questions[1]);
		const id h = ((id (*)(id, SEL, id))objc_msgSend)(dimensions, sel_objectForKey, questions[2]);
		width = key_number(w, sel_longLong);
		height = key_number(h, sel_longLong);
	}
	const id scale_object = copy_answer(questions[3]);
	const double scale = key_double(scale_object, sel_doubleValue);
	if (scale > 0 && width > 0) {
		screen_points = (double)width / scale;
	}
	const id canvas = copy_answer(questions[4]);
	double sizes[8] = {-1, -1, -1, -1, -1, -1, -1, -1};
	unsigned long pairs = 0, bytes_of_canvas = 0;
	if (key_answers(canvas, sel_length)) {
		bytes_of_canvas = (unsigned long)key_number(canvas, sel_length);
		if (bytes_of_canvas <= 4096 && key_answers(canvas, sel_bytes)) {
			const char *bytes = ((const char *(*)(id, SEL))objc_msgSend)(canvas, sel_bytes);
			pairs = bytes_of_canvas / 16 < 4 ? bytes_of_canvas / 16 : 4;
			for (unsigned long i = 0; i < pairs && bytes; ++i) {
				memcpy(&sizes[2 * i], bytes + 16 * i, 16);
			}
		}
	}
	(void)!emit_line(SAMPLE_PREFIX "keys: MobileGestalt in this process: main-screen-width %lld, main-screen-height %lld, "
	    "main-screen-scale %.3f; MainScreenCanvasSizes holds %lu bytes (%lu pairs read): %.1fx%.1f %.1fx%.1f %.1fx%.1f %.1fx%.1f",
	    width, height, scale, bytes_of_canvas, pairs, sizes[0], sizes[1], sizes[2], sizes[3], sizes[4],
	    sizes[5], sizes[6], sizes[7]);
	objc_autoreleasePoolPop(pool);
}

#ifdef PONG_SAMPLE_HOSTTEST
/* The answers of MobileGestalt as the test gives them: the dimensions as a dictionary of numbers, the scale as a
 * number and the canvas sizes as data, as the phone gives them; a question the test does not know is not answered. */
static void *
host_string_create(void *allocator, const char *text, unsigned encoding)
{
	return (void *)CFStringCreateWithCString(allocator, text, encoding);
}

static void *
host_copy_answer(void *question)
{
	const char *text = ((const char *(*)(id, SEL))objc_msgSend)((id)question, sel_UTF8String);
	if (!text) {
		return NULL;
	}
	if (!strcmp(text, "screen-dimensions")) {
		const id keys[2] = {((id (*)(id, SEL, const char *))objc_msgSend)((id)objc_getClass("NSString"),
		    sel_registerName("stringWithUTF8String:"), "main-screen-width"),
		    ((id (*)(id, SEL, const char *))objc_msgSend)((id)objc_getClass("NSString"), sel_registerName("stringWithUTF8String:"),
		        "main-screen-height")};
		const id values[2] = {((id (*)(id, SEL, long long))objc_msgSend)((id)objc_getClass("NSNumber"),
		    sel_registerName("numberWithLongLong:"), 1440),
		    ((id (*)(id, SEL, long long))objc_msgSend)((id)objc_getClass("NSNumber"), sel_registerName("numberWithLongLong:"), 3200)};
		return ((id (*)(id, SEL, const id *, const id *, unsigned long))objc_msgSend)((id)objc_getClass("NSDictionary"),
		    sel_registerName("dictionaryWithObjects:forKeys:count:"), values, keys, 2);
	}
	if (!strcmp(text, "main-screen-scale")) {
		return ((id (*)(id, SEL, double))objc_msgSend)((id)objc_getClass("NSNumber"), sel_registerName("numberWithDouble:"), 3.0);
	}
	if (!strcmp(text, "MainScreenCanvasSizes")) {
		const double canvas[4] = {1440, 3200, 0, 0};
		return ((id (*)(id, SEL, const void *, unsigned long))objc_msgSend)((id)objc_getClass("NSData"),
		    sel_registerName("dataWithBytes:length:"), canvas, 16);
	}
	return NULL;
}
#endif

static void
trace_reference(void)
{
	static bool asked;
	if (asked) {
		return;
	}
	asked = true;
	(void)!emit_line(SAMPLE_PREFIX "keys: GraphicsServices and MobileGestalt are asked for the reference size of the screen "
	    "(not UIKit)");
#ifdef PONG_SAMPLE_HOSTTEST
	(void)!emit_line(SAMPLE_PREFIX "keys: on this Mac the answers are the test's: a dictionary, a number and data");
	read_answers(host_copy_answer, host_string_create);
#else
	typedef CGSize (*screen_size_function)(void);
	void *graphics = dlopen("/System/Library/PrivateFrameworks/GraphicsServices.framework/GraphicsServices",
	    RTLD_LAZY | RTLD_NOLOAD);
	screen_size_function screen_size = graphics ? (screen_size_function)dlsym(graphics, "GSSystemGetScreenSize") : NULL;
	if (screen_size) {
		const CGSize size = screen_size();
		(void)!emit_line(SAMPLE_PREFIX "keys: the reference size of the screen as GraphicsServices gives it: {{%.3f,%.3f}}",
		    size.width, size.height);
	} else {
		(void)!emit_line(SAMPLE_PREFIX "keys: GraphicsServices does not give GSSystemGetScreenSize to this process");
	}
	void *gestalt = dlopen("/usr/lib/libMobileGestalt.dylib", RTLD_LAZY | RTLD_NOLOAD);
	void *(*copy_answer)(void *) = gestalt ? (void *(*)(void *))dlsym(gestalt, "MGCopyAnswer") : NULL;
	void *core = dlopen("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation", RTLD_LAZY | RTLD_NOLOAD);
	void *(*string_create)(void *, const char *, unsigned) = core ?
	    (void *(*)(void *, const char *, unsigned))dlsym(core, "CFStringCreateWithCString") : NULL;
	if (!copy_answer || !string_create) {
		(void)!emit_line(SAMPLE_PREFIX "keys: MobileGestalt or CoreFoundation does not answer to this process");
		return;
	}
	read_answers(copy_answer, string_create);
#endif
}

/* The traits of the screen, its own object: read. */
static void
trace_bounds(id traits, char *line, size_t capacity)
{
	const CGRect bounds = key_rect(traits, sel_bounds);
	(void)snprintf(line, capacity, "bounds {{%.3f,%.3f},{%.3f,%.3f}}, keyboard width %.3f, idiom %lld, orientation %lld, "
	    "split %d, floating %d, linear %d", bounds.origin.x, bounds.origin.y, bounds.size.width, bounds.size.height,
	    key_double(traits, sel_keyboardWidth), key_number(traits, sel_idiom), key_number(traits, sel_orientation),
	    key_flag(traits, sel_isSplit), key_flag(traits, sel_isFloating), key_flag(traits, sel_isLinear));
}

/* UIKit made the traits of the screen for a keyboard: what it put in them, and what the screen is to GraphicsServices
 * and MobileGestalt in this process (asked at the first of these lines). */
static id
traits_init_hook(id self, SEL command, id screen, long long orientation, bool floating, bool ignore_remote)
{
	static unsigned reports;
	const id made = traits_init_original(self, command, screen, orientation, floating, ignore_remote);
	if (reports >= TRACE_SIZES) {
		return made;
	}
	reports++;
	char line[400];
	trace_bounds(self, line, sizeof line);
	(void)!emit_line(SAMPLE_PREFIX "keys: UIKit made the traits of the screen for a keyboard (%u): %s; the screen is of class %s",
	    reports, line, screen ? class_getName(object_getClass(screen)) : "-");
	trace_reference();
	return made;
}

/* UIKit asked how big the keyboard is for an input mode: the size it computed, and what the traits it was given say. */
/* The width of the screen in points as MobileGestalt gives it (1440 over 3 here), known once the question of
 * read_answers was made; -1 when MobileGestalt does not answer. */
static double
keyboard_screen_points(void)
{
	if (screen_points < 0) {
		trace_reference();
	}
	return screen_points;
}

/* v261: +[UIKeyboard defaultSizeForInterfaceOrientation:] gives the keyboard's container its width by the class of
 * the device (414 points: the iPhone the artwork names), while the panel is 480 points wide: in v260 the container
 * (UIKeyboardAutomatic) was 414 wide around a keyboard laid out for 480, centred at 33 and then at 0.  The width is
 * raised to the screen's; the height stays. */
static CGSize
default_size_hook(id cls, SEL command, long long orientation)
{
	static unsigned reports;
	const CGSize size = default_size_original(cls, command, orientation);
	const double width = keyboard_screen_points();
	if (!(width > size.width)) {
		return size;
	}
	if (reports < TRACE_SIZES) {
		reports++;
		(void)!emit_line(SAMPLE_PREFIX "keys: the default size of the keyboard for orientation %lld is %.0f by %.0f; the screen is "
		    "%.0f points wide, and %.0f by %.0f is returned (the width of the screen)", orientation, size.width, size.height,
		    width, width, size.height);
	}
	return CGSizeMake(width, size.height);
}

/* v261: what the star is asked for when a key that changes the page is pressed ("123"), and what it holds after the
 * request: in v260 the key was found by the hit test and the page stayed. */
static intptr_t
set_name_hook(id self, SEL command, id name)
{
	static unsigned reports;
	char asked[160], before[96];
	unsigned report = 0;
	if (reports < TRACE_NAMES && key_answers(name, sel_UTF8String)) {
		report = ++reports;
		(void)key_text(name, asked, sizeof asked);
		(void)key_text(key_give(self, sel_keyplaneName), before, sizeof before);
	}
	const intptr_t result = set_name_original(self, command, name);
	if (report) {
		char after[96];
		(void)!emit_line(SAMPLE_PREFIX "keys: the keyboard is asked (ask %u at t=%llums) for the keyplane \"%s\"; it held \"%s\" "
		    "and holds \"%s\"", report, (unsigned long long)(now_ms() - started_ms), asked, before,
		    key_text(key_give(self, sel_keyplaneName), after, sizeof after));
	}
	return result;
}

static CGSize
star_size_hook(id cls, SEL command, id mode, id traits, long long type)
{
	static unsigned reports;
	const CGSize made = star_size_original(cls, command, mode, traits, type);
	/* v261: the width raised to the screen's (414 was returned for a screen 480 points wide) */
	const double screen = keyboard_screen_points();
	const CGSize size = screen > made.width ? CGSizeMake(screen, made.height) : made;
	if (reports >= TRACE_SIZES) {
		return size;
	}
	reports++;
	char line[400], mode_out[96];
	if (traits) {
		trace_bounds(traits, line, sizeof line);
	} else {
		(void)snprintf(line, sizeof line, "no traits were given");
	}
	(void)!emit_line(SAMPLE_PREFIX "keys: the size of the keyboard for an input mode (%u): %.3f by %.3f (returned %.3f by %.3f), "
	    "for keyboard type %lld, asked of class %s; the input mode %s; the traits: %s", reports, made.width, made.height, size.width,
	    size.height, type, class_getName(object_getClass(cls)), mode_text(mode, mode_out, sizeof mode_out), line);
	return size;
}

/* The traits of the screen that UIKit made for this keyboard: its own object, read. */
static void
trace_traits(id traits, id star, const char *how)
{
	static unsigned reports;
	if (!traits || reports >= 6 || !key_answers(traits, sel_bounds)) {
		return;
	}
	reports++;
	const CGRect bounds = key_rect(traits, sel_bounds);
	char star_name[96], keyplane[96];
	(void)!emit_line(SAMPLE_PREFIX "keys: the keyboard is %s with the screen traits UIKit made: bounds {{%.3f,%.3f},{%.3f,%.3f}}, "
	    "keyboard width %.3f, idiom %lld, orientation %lld, split %d, floating %d, linear %d; the star's name %s; its keyplane %s",
	    how, bounds.origin.x, bounds.origin.y, bounds.size.width, bounds.size.height,
	    key_double(traits, sel_keyboardWidth), key_number(traits, sel_idiom), key_number(traits, sel_orientation),
	    key_flag(traits, sel_isSplit), key_flag(traits, sel_isFloating), key_flag(traits, sel_isLinear),
	    key_text(key_give(star, sel_keyboardName), star_name, sizeof star_name),
	    key_text(key_give(star, sel_keyplaneName), keyplane, sizeof keyplane));
}

/* What the keyboard's views look like now that UIKit laid them out: reported when they changed. */
static void
trace_layout(id star)
{
	static unsigned reports;
	static char *last;
	static bool said;
	if (reports >= TRACE_REPORTS) {
		return;
	}
	if (!said) {
		said = true;
		(void)!emit_line(SAMPLE_PREFIX "keys: the keyboard's own views are read for the first time, after UIKit laid them out "
		    "(their frame, their bounds and the views above them)");
	}
	id pool = objc_autoreleasePoolPush();
	struct text text = {0};
	if (text_room(&text, 0)) {
		id above = key_give(star, sel_superview);
		id window = key_give(star, sel_window);
		id plane = key_give(star, sel_currentKeyplaneView);
		char frame[64], bounds[64], name[96];
		text_rect(frame, key_rect(star, sel_frame));
		text_rect(bounds, key_rect(star, sel_bounds));
		(void)!text_add(&text, "the star %s %s %s\n", class_getName(object_getClass(star)), frame, bounds);
		if (above) {
			text_rect(frame, key_rect(above, sel_frame));
			text_rect(bounds, key_rect(above, sel_bounds));
			(void)!text_add(&text, "above %s %s %s\n", class_getName(object_getClass(above)), frame, bounds);
			id higher = key_give(above, sel_superview);
			if (higher) {
				text_rect(frame, key_rect(higher, sel_frame));
				(void)!text_add(&text, "above %s %s\n", class_getName(object_getClass(higher)), frame);
			}
		}
		if (window) {
			text_rect(bounds, key_rect(window, sel_bounds));
			text_rect(frame, key_rect(window, sel_frame));
			(void)!text_add(&text, "window %s %s %s\n", class_getName(object_getClass(window)), frame, bounds);
		}
		char keyplane[96];
		(void)!text_add(&text, "names %s %s\n", key_text(key_give(star, sel_keyboardName), name, sizeof name),
		    key_text(key_give(star, sel_keyplaneName), keyplane, sizeof keyplane));
		if (plane) {
			const CGRect plane_frame = key_rect(plane, sel_frame);
			const CGRect plane_bounds = key_rect(plane, sel_bounds);
			text_rect(frame, plane_frame);
			text_rect(bounds, plane_bounds);
			(void)!text_add(&text, "keyplane view %s %s %s", class_getName(object_getClass(plane)), frame, bounds);
			if (plane_bounds.size.width > 0) {
				(void)!text_add(&text, " (width over bounds %.4f)", plane_frame.size.width / plane_bounds.size.width);
			}
			(void)!text_add(&text, "\n");
		}
		/* the views below the star and below the keyplane view (the keys, when they are views): class, frame, and for a
		 * key its display string */
		id below = key_give(star, sel_subviews);
		const unsigned below_count = count_of(below);
		for (unsigned i = 0; i < below_count && i < TRACE_BELOW; ++i) {
			const id view = object_at(below, i);
			text_rect(frame, key_rect(view, sel_frame));
			(void)!text_add(&text, "below the star: %u %s %s\n", i, class_getName(object_getClass(view)), frame);
		}
		if (plane) {
			id keys = key_give(plane, sel_subviews);
			const unsigned key_count = count_of(keys);
			for (unsigned i = 0; i < key_count && i < TRACE_BELOW; ++i) {
				const id view = object_at(keys, i);
				text_rect(frame, key_rect(view, sel_frame));
				(void)!text_add(&text, "below the keyplane view: %u %s %s", i, class_getName(object_getClass(view)), frame);
				if (key_answers(view, sel_displayString)) {
					char shown[96];
					(void)!text_add(&text, " \"%s\"", key_text(key_give(view, sel_displayString), shown, sizeof shown));
				}
				(void)!text_add(&text, "\n");
			}
		}
	}
	objc_autoreleasePoolPop(pool);
	if (text.length && last && !strcmp(last, text.data)) {
		free(text.data);
		return;
	}
	if (text.length) {
		if (reports < TRACE_REPORTS) {
			reports++;
			const char *next = text.data;
			const char *end = text.data + text.length;
			bool first = true;
			while (next < end) {
				const char *stop = memchr(next, '\n', (size_t)(end - next));
				const int length = stop ? (int)(stop - next) : (int)(end - next);
				if (first) {
					(void)!emit_line(SAMPLE_PREFIX "keys: report %u at t=%llums: the keyboard's views as UIKit laid them out: %.*s",
					    reports, (unsigned long long)(now_ms() - started_ms), length, next);
				} else {
					(void)!emit_line(SAMPLE_PREFIX "keys:   %.*s", length, next);
				}
				first = false;
				next = stop ? stop + 1 : end;
			}
		} else if (reports == TRACE_REPORTS) {
			reports++;
			(void)!emit_line(SAMPLE_PREFIX "keys: the keyboard's views changed again; no more reports (at most %u)", TRACE_REPORTS);
		}
		free(last);
		last = text.data;
	} else {
		free(text.data);
	}
}

static void
star_layout_hook(id self, SEL command)
{
	star_layout_original(self, command);
	trace_layout(self);
}

/* The input mode as text: its identifier, or the name it gives itself. */
static const char *
mode_text(id mode, char *out, size_t capacity)
{
	out[0] = 0;
	char identifier[160];
	if (key_answers(mode, sel_identifier)) {
		(void)snprintf(out, capacity, "%.110s", key_text(key_give(mode, sel_identifier), identifier, sizeof identifier));
	} else if (key_answers(mode, sel_identifierWithLayouts)) {
		(void)snprintf(out, capacity, "%.110s", key_text(key_give(mode, sel_identifierWithLayouts), identifier, sizeof identifier));
	}
	if (!out[0] && mode) {
		(void)snprintf(out, capacity, "(of class %s)", class_getName(object_getClass(mode)));
	}
	for (char *letter = out; *letter; ++letter) {
		if ((unsigned char)*letter < 0x20 || (unsigned char)*letter > 0x7e) {
			*letter = '?';
		}
	}
	return out;
}

static void
star_show_hook(id self, SEL command, id mode, id config, id input, id screen, id split)
{
	static unsigned shows;
	char mode_text_out[160], star_text[160];
	star_show_original(self, command, mode, config, input, screen, split);
	if (shows < TRACE_SIZES) {
		shows++;
		(void)!emit_line(SAMPLE_PREFIX "keys: the keyboard is shown (%u at t=%llums) with the input mode %s; the star is of class %s "
		    "and named %s", shows, (unsigned long long)(now_ms() - started_ms), mode_text(mode, mode_text_out, sizeof mode_text_out),
		    class_getName(object_getClass(self)), key_text(key_give(self, sel_keyboardName), star_text, sizeof star_text));
		trace_reference();
		trace_traits(screen, self, "shown");
	}
}

static void
star_reload_hook(id self, SEL command, id input, id screen, id split)
{
	star_reload_original(self, command, input, screen, split);
	trace_traits(screen, self, "laid out again");
}

static void
star_change_hook(id self, SEL command, id keyplane)
{
	static unsigned reports;
	if (reports >= TRACE_CHANGES) {
		star_change_original(self, command, keyplane);
		return;
	}
	reports++;
	char before[96], after[96], asked[96];
	const char *was = key_text(key_give(self, sel_keyplaneName), before, sizeof before);
	star_change_original(self, command, keyplane);
	(void)!emit_line(SAMPLE_PREFIX "keys: the keyboard changes its keyplane (change %u at t=%llums): was %s, is %s; asked for %s "
	    "of class %s", reports, (unsigned long long)(now_ms() - started_ms), was,
	    key_text(key_give(self, sel_keyplaneName), after, sizeof after),
	    key_text(key_give(keyplane, sel_name), asked, sizeof asked), keyplane ? class_getName(object_getClass(keyplane)) : "-");
	trace_layout(self);
}

static void
star_did_change_hook(id self, SEL command, id context)
{
	static unsigned reports;
	star_did_change_original(self, command, context);
	if (reports >= TRACE_CHANGES) {
		return;
	}
	reports++;
	const CGSize size = key_size(context, sel_size);
	char name[96];
	(void)!emit_line(SAMPLE_PREFIX "keys: the keyplane changed with a context (%u): now %s; the context's size %.3fx%.3f; the size "
	    "changed %d; self-sizing changed %d", reports,
	    key_text(key_give(self, sel_keyplaneName), name, sizeof name), size.width, size.height,
	    key_flag(context, sel_sizeDidChange) ? 1 : 0, key_flag(context, sel_selfSizingChanged) ? 1 : 0);
}

static id
star_hit_hook(id self, SEL command, id touch)
{
	const id key = star_hit_original(self, command, touch);
	static unsigned reports;
	static long long last_finger = -1;
	static char last_key[96];
	if (!key || reports >= TRACE_HITS || !touch) {
		return key;
	}
	char shown[96];
	const long long finger = key_number(touch, sel_fingerID);
	const char *name = key_text(key_give(key, sel_displayString), shown, sizeof shown);
	if (finger == last_finger && !strcmp(name, last_key)) {
		return key;
	}
	reports++;
	last_finger = finger;
	snprintf(last_key, sizeof last_key, "%s", name);
	const CGRect frame = key_rect(key, sel_frame);
	const CGPoint point = key_point(touch, sel_initialPoint);
	/* v274: the touch's own point in the star (on the phone its initialPoint is 0,0: that said nothing of where the
	 * touch was, and the user could not hit the globe key) */
	char where[96];
	where[0] = 0;
	if (key_answers(touch, sel_locationInView)) {
		const CGPoint in = ((CGPoint (*)(id, SEL, id))objc_msgSend)(touch, sel_locationInView, self);
		(void)snprintf(where, sizeof where, " (the touch is at %.1f,%.1f in the star)", in.x, in.y);
	}
	(void)!emit_line(SAMPLE_PREFIX "keys: a touch (hit %u at t=%llums) at %.1f,%.1f%s finds the key \"%s\" of class %s, whose frame "
	    "is {{%.1f,%.1f},{%.1f,%.1f}}", reports, (unsigned long long)(now_ms() - started_ms), point.x, point.y, where, name,
	    class_getName(object_getClass(key)), frame.origin.x, frame.origin.y, frame.size.width, frame.size.height);
	return key;
}

/* v262: the input modes a getter of the controller gives, as text for a line: strings, or modes that name themselves
 * (at most twelve; a list is never cut in the middle of a name). */
/* v269: an identifier (a string) or a mode that names itself, as text. */
static const char *
identifier_text(id object, char *out, size_t capacity)
{
	return key_answers(object, sel_UTF8String) ? key_text(object, out, capacity) : mode_text(object, out, capacity);
}

/* v269: a getter with one object argument, and a flag getter with one argument: asked only of an object that answers. */
static id
key_give2(id object, SEL getter, id argument)
{
	return ((id (*)(id, SEL, id))objc_msgSend)(object, getter, argument);
}

static bool
key_flag_with(id object, SEL getter, id argument)
{
	return ((bool (*)(id, SEL, id))objc_msgSend)(object, getter, argument);
}

static void
array_text(id list, char *out, size_t capacity)
{
	out[0] = 0;
	size_t used = 0;
	const unsigned count = key_answers(list, sel_count) ? count_of(list) : 0;
	for (unsigned i = 0; i < count && i < 12 && capacity - used > 100; ++i) {
		const id one = object_at(list, i);
		char text[160];
		if (key_answers(one, sel_UTF8String)) {
			(void)key_text(one, text, sizeof text);
		} else {
			(void)mode_text(one, text, sizeof text);
		}
		(void)snprintf(out + used, capacity - used, "%s%s", i ? ", " : "", text);
		used = strlen(out);
	}
}

static void
mode_list(id controller, SEL getter, char *out, size_t capacity)
{
	array_text(key_give(controller, getter), out, capacity);
}

/* A name for the line, or "(none)". */
static const char *
or_none(const char *text)
{
	return text && text[0] ? text : "(none)";
}

/* v262: the globe is tapped, or the keyboard asks which input mode comes next: -[UIKeyboardInputModeController
 * nextInputModeInPreferenceListForTraits:updatePreference:skipEmoji:] is wrapped, and after UIKit's own work the
 * controller is read with the guarded readers: what it holds, which modes are enabled, active and selectable, the
 * last used, the one planned and the one taken.  In v261 the Chinese keyboard came by the globe in Settings and never
 * again after the English layout was changed (the list of the enabled keyboards named another Pinyin than the one
 * planned as next). */
static id
next_mode_hook(id self, SEL command, id traits, bool update, signed char skip)
{
	static unsigned reports;
	const bool report = reports < TRACE_MODES;
	const id next = next_mode_original(self, command, traits, update, skip);
	if (!report) {
		return next;
	}
	reports++;
	char holding[160], enabled[320], active[320], selectable[320], last[160], planned[160], taken[160];
	(void)mode_text(key_give(self, sel_currentInputMode), holding, sizeof holding);
	mode_list(self, sel_enabledInputModeIdentifiers, enabled, sizeof enabled);
	mode_list(self, sel_activeInputModes, active, sizeof active);
	mode_list(self, sel_activeUserSelectableInputModeIdentifiers, selectable, sizeof selectable);
	(void)mode_text(key_give(self, sel_lastUsedInputMode), last, sizeof last);
	(void)mode_text(key_give(self, sel_nextInputModeToUse), planned, sizeof planned);
	(void)mode_text(next, taken, sizeof taken);
	(void)!emit_line(SAMPLE_PREFIX "keys: the next input mode is asked of the controller (ask %u at t=%llums; the preference is "
	    "updated %d; emoji skipped %d): the keyboard holds %s; enabled: %s; active: %s", reports,
	    (unsigned long long)(now_ms() - started_ms), update ? 1 : 0, (int)skip, or_none(holding), or_none(enabled), or_none(active));
	(void)!emit_line(SAMPLE_PREFIX "keys:   active and selectable: %s; last used %s; next to use %s; the next taken is %s",
	    or_none(selectable), or_none(last), or_none(planned), or_none(taken));
	return next;
}

#ifdef PONG_SAMPLE_HOSTTEST
/* The thread of the test of v263: it ends while its right is kept. */
static void *
ending_thread(void *unused)
{
	usleep(50000);
	return unused;
}

/* v263: the test of the race, on the sampler's own thread (the arrays are its).  A thread is made; its right is
 * taken while it lives; it ends; then comes what a tick does when a thread ended between the listing of the threads
 * and the watch: its right, as the listing left it, is tracked, the watch is asked, at the next tick the thread is
 * found gone and its right let go, and the watch let go.  The line says how many watches were kept: 0, for no right
 * could be taken.  The test's program asks for the guard exceptions iOS delivers; the library of v262 is ended by
 * them at the letting go of the watch, this one is not. */
static void
ended_watch_test(void)
{
	pthread_t pthread;
	const int made = pthread_create(&pthread, NULL, ending_thread, NULL);
	if (made != 0 || tracked_count >= SAMPLE_THREADS || watching_count >= SAMPLE_TOP) {
			if (made == 0) (void)pthread_join(pthread, NULL);
		(void)!emit_line(SAMPLE_PREFIX "notice: the test of v263 could not be made (thread %d, tracked %u, watching %u)",
		    made, tracked_count, watching_count);
		return;
	}
	const thread_t port = pthread_mach_thread_np(pthread);
	if (mach_port_mod_refs(mach_task_self(), port, MACH_PORT_RIGHT_SEND, 1) != KERN_SUCCESS) {
		(void)!emit_line(SAMPLE_PREFIX "notice: the test of v263 could not take a right of its thread");
		return;
	}
	pthread_join(pthread, NULL);   /* the thread ends: its port is dead; the right taken above is left */
	usleep(2000);
	struct tracked *slot = &tracked[tracked_count++];
	memset(slot, 0, sizeof *slot);
	slot->port = port;             /* as the listing left it */
	const unsigned before = watching_count;
	watch(port, 0);                /* the tick asks a watch */
	const unsigned kept = watching_count - before;
	(void)mach_port_deallocate(mach_task_self(), port);   /* the next tick finds the thread gone */
	tracked_count--;
	for (unsigned k = before; k < watching_count; ++k) {
		unwatch(&watching[k]);
	}
	watching_count = before;
	(void)!emit_line(SAMPLE_PREFIX "notice: the test of v263: a thread ended between the listing of the threads and the watch; "
	    "%u watches were kept for it", kept);
}
#endif

/* The hook takes the method's place: a method of the instances of a class, or one of the class.  False when the
 * class or the method is missing. */
static bool
trace_method(const char *class_name, const char *selector, bool class_method, IMP hook, IMP *original)
{
	const Class cls = objc_getClass(class_name);
	if (!cls) {
		return false;
	}
	Method method = class_method ? class_getClassMethod(cls, sel_registerName(selector)) : class_getInstanceMethod(cls, sel_registerName(selector));
	if (!method) {
		return false;
	}
	*original = method_getImplementation(method);
	method_setImplementation(method, hook);
	return true;
}

/* ---- v269: the switcher of the globe ---------------------------------------------------------------------------- *
 * Where the globe key ends (read in UIKit of 22H374): -[UIInputSwitcher handleGlobeKeyEvent:switcherIsVisible:] asks
 * inputModeIdentifierWithNextFlag: for the keyboard to switch to.  With the flag it is the identifier of the controller's
 * next input mode to use when the switcher's own list of available modes holds it, and otherwise the next of that list.
 * On v266, v267 and v268 that list did not hold the Chinese keyboard: the one tap on the globe always brought the emoji
 * keyboard, with the lists of keyboards right or not.  The hook lets UIKit's own method answer first; when the answer is
 * not a keyboard that is enabled and selectable, and such a keyboard is missing from the list, it is added to it and the
 * method is asked again (once: the second answer stands).  Everything is read only while UIKit is in that method. */
static id (*switcher_original)(id, SEL, bool);
static bool switcher_hooked;
static unsigned switcher_tries;
static void (*globe_action_original)(id, SEL, id, id, double, double, bool, id, id);

/* v270: the globe key's touch-up, as the star of the application hands it on (-[UIKeyboardLayoutStar
 * continueFromInternationalActionForTouchUp:withActions:timestamp:interval:didLongPress:prevActions:executionContext:]): said
 * at most once a second, so that a tap on the key is in the log whatever application shows the keyboard. */
static void
globe_action_hook(id self, SEL command, id touch_up, id actions, double timestamp, double interval, bool long_press, id prev, id context)
{
	static unsigned reports;
	static double last;
	globe_action_original(self, command, touch_up, actions, timestamp, interval, long_press, prev, context);
	const double now = now_us() / 1000000.0;
	if (reports < 40 && now - last >= 1.0) {
		reports++;
		last = now;
		/* v274: the star's international action continues the touch-up of every special key (123, ABC, return, shift and
		 * the globe key): until v273 this line said it was the globe key's */
		(void)!emit_line(SAMPLE_PREFIX "switcher: a special key's touch-up is handed on by the star (%u at t=%llums; a long press %d)", reports,
		    (unsigned long long)(now_ms() - started_ms), long_press ? 1 : 0);
	}
}

/* v270: the live wallpaper's display link.  CAFrameRateRange is three floats (v0, v1, v2 on arm64). */
#define SAMPLE_WALLPAPER_HZ 10.0f
#ifdef PONG_SAMPLE_HOSTTEST
#define SAMPLE_DISPLAYLINK_CLASS "PongTestDisplayLink"   /* this Mac loads QuartzCore with Foundation: a stand-in of another name */
#else
#define SAMPLE_DISPLAYLINK_CLASS "CADisplayLink"
#endif
static void (*wallpaper_rate_original)(id, SEL, float, float, float);
static unsigned wallpaper_rate_reports;
static bool wallpaper_on, wallpaper_hooked;
static unsigned wallpaper_tries;

/* v275: the live wallpaper rests when nobody touches the phone.  On v273's second session the phone lay on its lock
 * screen for 27 minutes with the wallpaper at ten frames a second and was touched in one second of them: the system
 * used a third of a second of processor time a second for it (the kernel's GPU path 156 ms, the render server 118).
 * A thread of this process asks the kernel once a second how long nobody has touched the phone nor lit its panel
 * (kern.thor_touch_idle_ms); after SAMPLE_WALLPAPER_REST_AFTER_S it holds the link at SAMPLE_WALLPAPER_REST_HZ, and
 * at the first touch at ten again.  A kernel that has no such number (before v275) ends the thread: nothing changes. */
#ifdef PONG_SAMPLE_HOSTTEST
#define SAMPLE_WALLPAPER_REST_AFTER_S 3    /* the test has not minutes */
#else
#define SAMPLE_WALLPAPER_REST_AFTER_S 15
#endif
#define SAMPLE_WALLPAPER_REST_HZ 2.0f
static id wallpaper_link;                  /* the link the hook saw last, retained: the thread speaks to it */
static SEL wallpaper_rate_command, wallpaper_sel_retain, wallpaper_sel_release;
static pthread_mutex_t wallpaper_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t wallpaper_changed = PTHREAD_COND_INITIALIZER;
static float wallpaper_burst_hz;
static unsigned wallpaper_burst_reports;
static bool wallpaper_resting;
static uint64_t wallpaper_transition_until; /* monotonic ms, zero outside a burst */
static uint64_t wallpaper_last_transition;
static unsigned wallpaper_rest_reports;
static uint32_t (*wallpaper_touch_idle_ms)(void);
#ifdef PONG_SAMPLE_HOSTTEST
static uint32_t host_no_touch_answer(void) { return 0; }   /* until the test's program gives its own answer */
/* The test's program gives its answer (on the phone the kernel's number) through this, which the phone's library has not. */
void pong_sample_host_touch_idle_answer(uint32_t (*answer)(void)) { wallpaper_touch_idle_ms = answer; }
#endif

#ifdef PONG_SAMPLE_HOSTTEST
static uint32_t wallpaper_test_pressure;
void pong_sample_host_writer_pressure(uint32_t value) {
	__atomic_store_n(&wallpaper_test_pressure, value, __ATOMIC_RELAXED);
}
#endif
static bool
wallpaper_writer_pressure(void)
{
#ifdef PONG_SAMPLE_HOSTTEST
	return __atomic_load_n(&wallpaper_test_pressure, __ATOMIC_RELAXED) != 0;
#else
	uint32_t value = 0;
	size_t size = sizeof value;
	return sysctlbyname("kern.thor_writer_pressure", &value, &size, NULL, 0) == 0 &&
	    size == sizeof value && value != 0;
#endif
}

/* The kernel's number; UINT32_MAX when it does not answer. */
#ifndef PONG_SAMPLE_HOSTTEST
static uint32_t
wallpaper_touch_idle_ms_kernel(void)
{
	uint32_t ms = 0;
	size_t size = sizeof ms;
	if (sysctlbyname("kern.thor_touch_idle_ms", &ms, &size, NULL, 0) != 0 || size != sizeof ms) {
		return UINT32_MAX;
	}
	return ms;
}
#endif

/* The link is held at `hz` (through the method as it was) and that is said, at most sixteen times. */
static void
wallpaper_hold(id link, SEL command, float hz, const char *why, uint32_t idle)
{
	const float minimum = hz, maximum = hz, preferred = hz;
	wallpaper_rate_original(link, command, minimum, maximum, preferred);
	if (wallpaper_rest_reports < 16) {
		wallpaper_rest_reports++;
		(void)!emit_line(SAMPLE_PREFIX "wallpaper: %s (%u ms since the last touch): the live wallpaper's frame rate range is made (%.0f, %.0f, %.0f)",
		    why, idle, (double)minimum, (double)maximum, (double)preferred);
	}
}

static void *
wallpaper_rest(void *argument)
{
	(void)argument;
	for (;;) {
		pthread_mutex_lock(&wallpaper_lock);
		const uint64_t start = now_ms();
		uint64_t wait_ms = 1000;
		if (wallpaper_transition_until) {
			wait_ms = wallpaper_transition_until > start ? wallpaper_transition_until - start : 0;
			if (wallpaper_burst_hz > 15 && wait_ms > 120) wait_ms = 120;
		}
		if (wait_ms) {
			struct timespec delay = {(time_t)(wait_ms / 1000), (long)(wait_ms % 1000) * 1000000L};
			pthread_cond_timedwait_relative_np(&wallpaper_changed, &wallpaper_lock, &delay);
		}
		pthread_mutex_unlock(&wallpaper_lock);
		if (!wallpaper_touch_idle_ms) {
			return NULL;
		}
		const uint32_t idle = wallpaper_touch_idle_ms();
		if (idle == UINT32_MAX) {
			(void)!emit_line(SAMPLE_PREFIX "wallpaper: this kernel does not say how long nobody has touched the phone (kern.thor_touch_idle_ms): "
			    "the live wallpaper runs at %.0f a second all the time", (double)SAMPLE_WALLPAPER_HZ);
			return NULL;
		}
		pthread_mutex_lock(&wallpaper_lock);
		const bool rest = idle >= SAMPLE_WALLPAPER_REST_AFTER_S * 1000u;
		const bool expired = wallpaper_transition_until && now_ms() >= wallpaper_transition_until;
		const bool congested = !rest && !expired && wallpaper_transition_until &&
		    wallpaper_burst_hz > 15 && wallpaper_writer_pressure();
		if (!wallpaper_link || (rest == wallpaper_resting && !expired && !congested)) {
			pthread_mutex_unlock(&wallpaper_lock);
			continue;
		}
		wallpaper_resting = rest;
		if (congested) wallpaper_burst_hz = 15;
		else wallpaper_transition_until = 0;
		id link = ((id (*)(id, SEL))objc_msgSend)(wallpaper_link, wallpaper_sel_retain);
		SEL command = wallpaper_rate_command;
		pthread_mutex_unlock(&wallpaper_lock);
		wallpaper_hold(link, command, rest ? SAMPLE_WALLPAPER_REST_HZ : congested ? 15.0f : SAMPLE_WALLPAPER_HZ,
		    congested ? "the display writer missed its budget" : rest ? "nobody has touched the phone" : expired ? "the transition ended" : "a touch came", idle);
		((void (*)(id, SEL))objc_msgSend)(link, wallpaper_sel_release);
	}
}

static void
wallpaper_rest_start(void)
{
#ifdef PONG_SAMPLE_HOSTTEST
	wallpaper_touch_idle_ms = host_no_touch_answer;
#else
	wallpaper_touch_idle_ms = wallpaper_touch_idle_ms_kernel;
#endif
	if (!wallpaper_touch_idle_ms) {
		return;
	}
	wallpaper_sel_retain = sel_registerName("retain");
	wallpaper_sel_release = sel_registerName("release");
	pthread_attr_t attributes;
	pthread_t thread;
	if (pthread_attr_init(&attributes) != 0 ||
	    pthread_attr_setdetachstate(&attributes, PTHREAD_CREATE_DETACHED) != 0 ||
	    pthread_create(&thread, &attributes, wallpaper_rest, NULL) != 0) {
		(void)!emit_line(SAMPLE_PREFIX "wallpaper: the thread that lets the live wallpaper rest could not be made");
		return;
	}
	pthread_attr_destroy(&attributes);
	(void)!emit_line(SAMPLE_PREFIX "wallpaper: a thread of this process lets the live wallpaper rest at %.0f a second after %u s without a touch",
	    (double)SAMPLE_WALLPAPER_REST_HZ, (unsigned)SAMPLE_WALLPAPER_REST_AFTER_S);
}

static void
wallpaper_rate_hook(id self, SEL command, float minimum, float maximum, float preferred)
{
	const float asked[3] = {minimum, maximum, preferred};
	/* Mercury requests at least 80 Hz during the unlock transition. Give it a
	 * short 30 Hz window when a touch or wake is recent. A repeated request
	 * cannot prolong a burst, and idle wallpapers retain the 2 Hz limit. */
	const uint64_t now = now_ms();
	const uint32_t idle = minimum >= 80.0f && wallpaper_touch_idle_ms ? wallpaper_touch_idle_ms() : UINT32_MAX;
	pthread_mutex_lock(&wallpaper_lock);
	if (idle < 5000 && (!wallpaper_last_transition || now - wallpaper_last_transition >= 5000)) {
		wallpaper_resting = false;
		wallpaper_last_transition = now;
		wallpaper_transition_until = now + 600;
		wallpaper_burst_hz = wallpaper_writer_pressure() ? 15 : 30;
		pthread_cond_signal(&wallpaper_changed);
		if (wallpaper_burst_reports++ < 8)
			(void)!emit_line(SAMPLE_PREFIX "wallpaper v283: unlock ceiling=%.0f Hz for up to 600 ms; writer feedback active",
			    (double)wallpaper_burst_hz);
	}
	const float ceiling = wallpaper_resting ? SAMPLE_WALLPAPER_REST_HZ :
	    now < wallpaper_transition_until ? wallpaper_burst_hz : SAMPLE_WALLPAPER_HZ;
	id old = NULL;
	if (self != wallpaper_link) {
		SEL retain = sel_registerName("retain");
		((void (*)(id, SEL))objc_msgSend)(self, retain);
		old = wallpaper_link;
		wallpaper_link = self;
		wallpaper_rate_command = command;
	}
	pthread_mutex_unlock(&wallpaper_lock);
	if (old) ((void (*)(id, SEL))objc_msgSend)(old, sel_registerName("release"));
	if (maximum > ceiling) maximum = ceiling;
	if (preferred > ceiling) preferred = ceiling;
	if (minimum > maximum) minimum = maximum;
	wallpaper_rate_original(self, command, minimum, maximum, preferred);
	if (wallpaper_rate_reports < 8) {
		wallpaper_rate_reports++;
		(void)!emit_line(SAMPLE_PREFIX "wallpaper: the live wallpaper's frame rate range (minimum %.0f, maximum %.0f, preferred %.0f) is made (%.0f, %.0f, %.0f)",
		    asked[0], asked[1], asked[2], minimum, maximum, preferred);
	}
}

static unsigned
wallpaper_install(const char *name)
{
	/* wrapped once (the pointer of the original says whether it was); looked for again while it is not, for the class
	 * may be loaded after this library; said at the first look and at every look that finds it */
	const unsigned look = wallpaper_tries++;
	unsigned hooked = 1;
	if (!wallpaper_rate_original) {
		hooked = trace_method(SAMPLE_DISPLAYLINK_CLASS, "setPreferredFrameRateRange:", false, (IMP)wallpaper_rate_hook,
		    (IMP *)&wallpaper_rate_original);
	}
	if (look == 0 || hooked) {
		(void)!emit_line(SAMPLE_PREFIX "wallpaper: in %s: %u of 1 methods of the display link are wrapped (the live wallpaper's frame rate is held at %.0f a second)",
		    name, hooked, (double)SAMPLE_WALLPAPER_HZ);
	}
	return hooked;
}
static SEL sel_availableInputModes, sel_setAvailableInputModes, sel_sharedInputModeController, sel_inputModeWithIdentifier,
    sel_hardwareLayout, sel_isEmojiInputMode, sel_containsObject, sel_arrayByAddingObjectsFromArray, sel_arrayWithObjects_count;

static id
switcher_hook(id self, SEL command, bool next)
{
	static unsigned reports;
	const id first = switcher_original(self, command, next);
	if (!next) {
		return first;
	}
	/* class_respondsToSelector asks about the instances of a class: a class method is the metaclass's */
	Class controllers = objc_getClass("UIKeyboardInputModeController");
	if (!controllers || !class_respondsToSelector(object_getClass((id)controllers), sel_sharedInputModeController) ||
	    !key_answers(self, sel_availableInputModes) || !key_answers(self, sel_setAvailableInputModes)) {
		return first;
	}
	const id controller = ((id (*)(id, SEL))objc_msgSend)((id)controllers, sel_sharedInputModeController);
	if (!controller) {
		return first;
	}
	const id list = key_give(self, sel_availableInputModes);
	/* The list is read as text now: once the switcher is given another list it lets this one go, and the pointer to
	 * it would dangle (the host test found exactly that). */
	char available[400], selectable_text[400], current[160], planned[160], first_text[160], result_text[160];
	array_text(list, available, sizeof available);
	mode_list(controller, sel_activeUserSelectableInputModeIdentifiers, selectable_text, sizeof selectable_text);
	(void)mode_text(key_give(controller, sel_currentInputMode), current, sizeof current);
	(void)mode_text(key_give(controller, sel_nextInputModeToUse), planned, sizeof planned);
	(void)identifier_text(first, first_text, sizeof first_text);
	const id selectable = key_give(controller, sel_activeUserSelectableInputModeIdentifiers);
	const bool lists = key_answers(list, sel_count) && key_answers(list, sel_containsObject) &&
	    key_answers(selectable, sel_count) && key_answers(list, sel_arrayByAddingObjectsFromArray);
	const unsigned count = lists ? count_of(selectable) : 0;
	id wanted[4];
	unsigned wanted_count = 0;
	char added[400];
	added[0] = 0;
	size_t used = 0;
	for (unsigned i = 0; i < count && wanted_count < 4; ++i) {
		const id one = object_at(selectable, i);
		if (!key_answers(one, sel_UTF8String) || key_flag_with(list, sel_containsObject, one)) {
			continue;                           /* the list holds it already */
		}
		const id mode = key_answers(controller, sel_inputModeWithIdentifier) ? key_give2(controller, sel_inputModeWithIdentifier, one) : NULL;
		char text[160];
		(void)key_text(one, text, sizeof text);
		const bool emoji = mode && key_answers(mode, sel_isEmojiInputMode) && key_flag_with(mode, sel_isEmojiInputMode, NULL);
		const id hardware = mode && key_answers(mode, sel_hardwareLayout) ? key_give(mode, sel_hardwareLayout) : NULL;
		if (used + strlen(text) + 96 < sizeof added) {
			used += (size_t)snprintf(added + used, sizeof added - used, "%s%s (%s; a hardware layout: %s)", wanted_count ? ", " : "",
			    text, mode ? class_getName(object_getClass(mode)) : "the controller has no mode for it",
			    hardware ? class_getName(object_getClass(hardware)) : "none");
		}
		if (!mode || emoji) {
			continue;                           /* the emoji keyboard keeps the place UIKit gave it */
		}
		wanted[wanted_count++] = one;
	}
	id result = first;
	bool asked_again = false;
	if (wanted_count) {
		const id more = ((id (*)(id, SEL, id))objc_msgSend)(list, sel_arrayByAddingObjectsFromArray,
		    ((id (*)(id, SEL, id *, unsigned))objc_msgSend)((id)objc_getClass("NSArray"), sel_arrayWithObjects_count, wanted, wanted_count));
		((void (*)(id, SEL, id))objc_msgSend)(self, sel_setAvailableInputModes, more);
		result = switcher_original(self, command, next);
		asked_again = true;
	}
	if (reports < TRACE_MODES) {
		reports++;
		(void)identifier_text(result, result_text, sizeof result_text);
		(void)!emit_line(SAMPLE_PREFIX "switcher: the globe asks for the next keyboard (%u at t=%llums; the switcher is of class %s): "
		    "its list holds %s; selectable: %s; the controller holds %s; next to use %s; missing and %s: %s; UIKit's first answer was %s; "
		    "the answer that stands is %s", reports, (unsigned long long)(now_ms() - started_ms), class_getName(object_getClass(self)),
		    or_none(available), or_none(selectable_text), or_none(current), or_none(planned), asked_again ? "added" : "not added",
		    or_none(added), or_none(first_text), or_none(result_text));
	}
	return result;
}

/* v274: the switcher's list of keyboards after UIKit loads it again.  On the phone (v269 and v273) a tap on the globe
 * brought the emoji keyboard every time: -[UIInputSwitcher handleSwitchingKeyEvent:] counts availableInputModes and takes
 * the globe's own path (handleGlobeKeyEvent:, and so the hook of v269) only when there are two or more; otherwise the key is
 * the emoji key's.  -[UIInlineInputSwitcher reloadInputModes] builds the list from the active input modes, the emoji
 * keyboard left out, and on the phone fewer than two came of it.  So the list is made whole here after it is loaded again:
 * fewer than two, and it is made from the keyboards the controller says are selectable, the emoji one left out.
 * There are two switchers.  +[UIInputSwitcher sharedInstance] makes UIIndicatorInputSwitcher, a subclass of
 * UIInlineInputSwitcher, when the language indicator is on, and UIHUDInputSwitcher otherwise; the HUD one keeps no list of
 * its own: it answers [view inputModes] and forwards reloadInputModes to its UIInputSwitcherView, whose list is a mutable
 * array (removeAllObjects, then addObject: for each identifier).  So the list is made whole after the reload of
 * UIInlineInputSwitcher (set on the switcher: setAvailableInputModes:) and after the reload of UIInputSwitcherView (the
 * missing identifiers are added to its array).  The budget is for the lines only: the list is always made whole, whatever
 * the count of the lines.  UIKit is asked nothing outside its own work. */
static void (*inline_reload_original)(id, SEL);
static void (*view_reload_original)(id, SEL);
static unsigned switcher_list_reports, switcher_reload_said;

static void
switcher_list_whole_body(id self)
{
	const bool on_switcher = key_answers(self, sel_availableInputModes);
	if (!on_switcher && !key_answers(self, sel_inputModes)) {
		return;
	}
	const id list = key_give(self, on_switcher ? sel_availableInputModes : sel_inputModes);
	const unsigned count = key_answers(list, sel_count) ? count_of(list) : 0;
	if (count >= 2) {
		return;                             /* as on a device whose lists are whole */
	}
	Class controllers = objc_getClass("UIKeyboardInputModeController");
	Class arrays = objc_getClass("NSArray");
	if (!controllers || !arrays || !class_respondsToSelector(object_getClass((id)controllers), sel_sharedInputModeController) ||
	    !class_respondsToSelector(object_getClass((id)arrays), sel_arrayWithObjects_count)) {
		return;
	}
	const id controller = ((id (*)(id, SEL))objc_msgSend)((id)controllers, sel_sharedInputModeController);
	const id selectable = key_give(controller, sel_activeUserSelectableInputModeIdentifiers);
	if (!controller || !key_answers(selectable, sel_count) || !key_answers(selectable, sel_objectAtIndex)) {
		return;
	}
	/* every keyboard that is selectable and is not the emoji one, and those of them the list lacks */
	id all[8], missing[8];
	unsigned all_count = 0, missing_count = 0;
	const bool holds = key_answers(list, sel_containsObject);
	for (unsigned i = 0; i < count_of(selectable) && all_count < 8; ++i) {
		const id one = object_at(selectable, i);
		const id mode = key_answers(controller, sel_inputModeWithIdentifier) ? key_give2(controller, sel_inputModeWithIdentifier, one) : NULL;
		if (!mode || (key_answers(mode, sel_isEmojiInputMode) && key_flag_with(mode, sel_isEmojiInputMode, NULL))) {
			continue;                       /* the controller has no mode for it, or it is the emoji keyboard */
		}
		all[all_count++] = one;
		if (!holds || !key_flag_with(list, sel_containsObject, one)) {
			missing[missing_count++] = one;
		}
	}
	/* a switcher takes another list (every keyboard that may be switched to); a view takes what it lacks into its own */
	const bool sets = key_answers(self, sel_setAvailableInputModes);
	const bool adds = !on_switcher && key_answers(list, sel_addObject);
	const char *why = NULL;
	if (!sets && !adds) {
		why = "and the switcher offers no way to change its list";
	} else if ((sets ? all_count : count + missing_count) < 2) {
		why = "and the controller offers fewer than two keyboards that are not the emoji keyboard";
	}
	if (why) {
		if (switcher_list_reports < TRACE_SWITCHER_LISTS) {
			switcher_list_reports++;
			char held[400];
			array_text(list, held, sizeof held);
			(void)!emit_line(SAMPLE_PREFIX "switcher: the switcher's list of keyboards holds %s (%u, in a switcher of class %s): %s",
			    or_none(held), count, class_getName(object_getClass(self)), why);
		}
		return;
	}
	char held[400], made[400];
	array_text(list, held, sizeof held);
	if (sets) {
		const id more = ((id (*)(id, SEL, id *, unsigned))objc_msgSend)((id)arrays, sel_arrayWithObjects_count, all, all_count);
		((void (*)(id, SEL, id))objc_msgSend)(self, sel_setAvailableInputModes, more);
		array_text(more, made, sizeof made);
	} else {
		for (unsigned i = 0; i < missing_count; ++i) {
			((void (*)(id, SEL, id))objc_msgSend)(list, sel_addObject, missing[i]);
		}
		array_text(list, made, sizeof made);
	}
	if (switcher_list_reports < TRACE_SWITCHER_LISTS) {
		switcher_list_reports++;
		(void)!emit_line(SAMPLE_PREFIX "switcher: the switcher's list of keyboards held %s (%u): it is made from the selectable keyboards "
		    "(%u in it now, in a switcher of class %s): %s", or_none(held), count, sets ? all_count : count + missing_count,
		    class_getName(object_getClass(self)), or_none(made));
	}
}

/* v275: the count of the switch is made here.  -[UIInputSwitcher handleSwitchingKeyEvent:] takes the globe's own path only
 * when its list holds two keyboards or more, and on v274's first session a tap on the globe (the star took its touch-up)
 * brought the emoji keyboard: the switcher that decided then had a list this library's reload hook never saw.  The list of
 * the receiver is made whole before UIKit counts it, and what it held and holds is said. */
typedef void (*SwitchKeyIMP)(id, SEL, id);
static IMP base_key_original, inline_key_original, hud_key_original, indicator_key_original;
static unsigned switching_key_reports;

/* v276: the whole list, built from the selectable keyboards (the emoji one left out), kept while the selectable list is the
 * same; the getter of the switcher answers with it when its own list holds fewer than two. */
static id switcher_whole_list, switcher_whole_source;
static unsigned switcher_answer_reports, switcher_making;

static id
switcher_list_answer(void)
{
	Class controllers = objc_getClass("UIKeyboardInputModeController");
	Class arrays = objc_getClass("NSArray");
	if (!controllers || !arrays || !class_respondsToSelector(object_getClass((id)controllers), sel_sharedInputModeController) ||
	    !class_respondsToSelector(object_getClass((id)arrays), sel_arrayWithObjects_count)) {
		return NULL;
	}
	const id controller = ((id (*)(id, SEL))objc_msgSend)((id)controllers, sel_sharedInputModeController);
	const id selectable = key_give(controller, sel_activeUserSelectableInputModeIdentifiers);
	if (!selectable || !key_answers(selectable, sel_count) || !key_answers(selectable, sel_objectAtIndex)) {
		return NULL;
	}
	if (switcher_whole_list && selectable == switcher_whole_source) {
		return switcher_whole_list;         /* the same selectable keyboards as when it was made */
	}
	id all[8];
	unsigned count = 0;
	for (unsigned i = 0; i < count_of(selectable) && count < 8; ++i) {
		const id one = object_at(selectable, i);
		const id mode = key_answers(controller, sel_inputModeWithIdentifier) ? key_give2(controller, sel_inputModeWithIdentifier, one) : NULL;
		if (!mode || (key_answers(mode, sel_isEmojiInputMode) && key_flag_with(mode, sel_isEmojiInputMode, NULL))) {
			continue;                       /* the controller has no mode for it, or it is the emoji keyboard */
		}
		all[count++] = one;
	}
	if (count < 2) {
		return NULL;
	}
	const id list = ((id (*)(id, SEL, id *, unsigned))objc_msgSend)((id)arrays, sel_arrayWithObjects_count, all, count);
	if (list) {
		if (switcher_whole_list) {
			((void (*)(id, SEL))objc_msgSend)(switcher_whole_list, sel_registerName("release"));
		}
		switcher_whole_list = ((id (*)(id, SEL))objc_msgSend)(list, sel_retain);
		switcher_whole_source = ((id (*)(id, SEL))objc_msgSend)(selectable, sel_retain);
	}
	return switcher_whole_list;
}

/* v277: one wrapped class and the implementation it had (called back for its own instances).  A class that does not
 * implement the getter itself is not wrapped: UIInputSwitcher's own implementation is an assertion, 'Subclass must
 * implement' (UIInputSwitcher.m:588), and v276's single original called it for every subclass's instances. */
typedef id (*ModesIMP)(id, SEL);
static IMP base_modes_original, inline_modes_original, hud_modes_original, indicator_modes_original;

/* True when the class itself (not a superclass) has an instance method of this name. */
static bool
class_defines(Class cls, const char *selector)
{
	unsigned count = 0;
	Method *methods = class_copyMethodList(cls, &count);
	bool found = false;
	for (unsigned i = 0; i < count && !found; ++i) {
		const char *name = sel_getName(method_getName(methods[i]));
		found = name && !strcmp(name, selector);
	}
	if (methods) {
		free(methods);
	}
	return found;
}

static id
available_modes_hook(id self, SEL command, IMP original)
{
	const id list = ((ModesIMP)original)(self, command);
	if (__atomic_load_n(&switcher_making, __ATOMIC_RELAXED)) {
		return list;                        /* the library's own making whole reads the list as it is */
	}
	const unsigned count = list && key_answers(list, sel_count) ? count_of(list) : 0;
	id whole = NULL;
	if (count < 2) {
		__atomic_fetch_add(&switcher_making, 1U, __ATOMIC_RELAXED);   /* the building asks the controller, which may ask a list */
		whole = switcher_list_answer();
		__atomic_fetch_sub(&switcher_making, 1U, __ATOMIC_RELAXED);
	}
	if (whole && switcher_answer_reports < 8) {
		switcher_answer_reports++;
		(void)!emit_line(SAMPLE_PREFIX "switcher: the list of a switcher of class %s held %u keyboards: it is answered with %u",
		    class_getName(object_getClass(self)), count, count_of(whole));
	}
	return whole ? whole : list;
}

/* v278: the classes of UIKit that carry "InputSwitcher", with their methods whose names hold Globe, Switch, Emoji or Internat
 * (at most four lines a process): the switch of the keyboard in Settings is one of them, and a tap there called no method the
 * library had wrapped. */
static void
globe_classes(const char *process)
{
	int total = objc_getClassList(NULL, 0);
	if (total <= 0 || total > 20000) {
		return;
	}
	Class *all = (Class *)malloc(sizeof(Class) * (size_t)total);
	if (!all) {
		return;
	}
	const int capacity = total;
	total = objc_getClassList(all, capacity);
	if (total > capacity) total = capacity;
	unsigned lines = 0;
	for (int i = 0; i < total && lines < 4; ++i) {
		const char *name = class_getName(all[i]);
		if (!name || !strstr(name, "InputSwitcher")) {
			continue;
		}
		unsigned count = 0;
		Method *methods = class_copyMethodList(all[i], &count);
		char text[520];
		size_t used = 0;
		used += (size_t)snprintf(text + used, sizeof text - used, "switcher: in %s: class %s has", process, name);
		unsigned listed = 0;
		for (unsigned k = 0; k < count && used < sizeof text - 48; ++k) {
			const char *sel = sel_getName(method_getName(methods[k]));
			if (!sel || !(strstr(sel, "Globe") || strstr(sel, "globe") || strstr(sel, "Switch") || strstr(sel, "Emoji") || strstr(sel, "Internat"))) {
				continue;
			}
			used += (size_t)snprintf(text + used, sizeof text - used, " %s", sel);
			listed++;
		}
		if (methods) {
			free(methods);
		}
		if (listed) {
			lines++;
			(void)!emit_line(SAMPLE_PREFIX "%s", text);
		}
	}
	free(all);
}

/* A super call keeps the receiver. Each replacement therefore keeps the IMP
 * of its declaring class, independently of the receiver's runtime class. */
struct switcher_method { const char *class_name; IMP replacement; IMP *original; };
static void
install_switcher_methods(const struct switcher_method *methods, unsigned count, const char *selector)
{
	for (unsigned i = 0; i < count; ++i) {
		const struct switcher_method *entry = &methods[i];
		Class cls = objc_getClass(entry->class_name);
		if (!*entry->original && cls && class_defines(cls, selector)) {
			(void)trace_method(entry->class_name, selector, false, entry->replacement, entry->original);
		}
	}
}

static id base_modes_hook(id self, SEL cmd)
{
	return available_modes_hook(self, cmd, base_modes_original);
}
static id inline_modes_hook(id self, SEL cmd)
{
	return available_modes_hook(self, cmd, inline_modes_original);
}
static id hud_modes_hook(id self, SEL cmd)
{
	return available_modes_hook(self, cmd, hud_modes_original);
}
static id indicator_modes_hook(id self, SEL cmd)
{
	return available_modes_hook(self, cmd, indicator_modes_original);
}

static void
available_modes_install(void)
{
	static const struct switcher_method methods[] = {
		{"UIInputSwitcher", (IMP)base_modes_hook, &base_modes_original},
		{"UIInlineInputSwitcher", (IMP)inline_modes_hook, &inline_modes_original},
		{"UIHUDInputSwitcher", (IMP)hud_modes_hook, &hud_modes_original},
		{"UIIndicatorInputSwitcher", (IMP)indicator_modes_hook, &indicator_modes_original},
	};
	install_switcher_methods(methods, sizeof methods / sizeof methods[0], "availableInputModes");
}

static unsigned
switcher_list_count(id self)
{
	const id list = key_answers(self, sel_availableInputModes) ? key_give(self, sel_availableInputModes) : key_give(self, sel_inputModes);
	return key_answers(list, sel_count) ? count_of(list) : 0;
}

static SEL sel_view;

static void switcher_list_made_whole(id self);      /* v276: declared here, defined after the making whole it wraps */

static void
switching_key_hook(id self, SEL command, id event, IMP original)
{
	const unsigned before = switcher_list_count(self);
	/* a switcher of the HUD keeps no list of its own: its view does (v275's report: 0 of its own, 0 after the write) */
	const id view = key_answers(self, sel_view) ? key_give(self, sel_view) : NULL;
	if (view) {
		switcher_list_made_whole(view);
	}
	switcher_list_made_whole(self);
	const unsigned after = switcher_list_count(self);
	if (switching_key_reports < 12) {
		switching_key_reports++;
		(void)!emit_line(SAMPLE_PREFIX "switcher: the globe's switch (the %u of this process): a switcher of class %s held %u keyboards; "
		    "when the list was made whole it held %u", switching_key_reports, class_getName(object_getClass(self)), before, after);
	}
	((SwitchKeyIMP)original)(self, command, event);
}

/* The making whole, with the getter's own answer kept out of it (it reads the list as it is). */
static void
switcher_list_made_whole(id self)
{
	__atomic_fetch_add(&switcher_making, 1U, __ATOMIC_RELAXED);
	switcher_list_whole_body(self);
	__atomic_fetch_sub(&switcher_making, 1U, __ATOMIC_RELAXED);
}

static void
inline_reload_hook(id self, SEL command)
{
	if (inline_reload_original) inline_reload_original(self, command);
	switcher_list_made_whole(self);
}

static void
view_reload_hook(id self, SEL command)
{
	if (view_reload_original) view_reload_original(self, command);
	switcher_list_made_whole(self);
}

/* v275: the switch itself, in every class of the switcher that has the method (a subclass may override it: then its own
 * implementation is wrapped, and the base one when the subclass calls through).  Wrapped once per class. */
static void base_key_hook(id self, SEL cmd, id event)
{
	switching_key_hook(self, cmd, event, base_key_original);
}
static void inline_key_hook(id self, SEL cmd, id event)
{
	switching_key_hook(self, cmd, event, inline_key_original);
}
static void hud_key_hook(id self, SEL cmd, id event)
{
	switching_key_hook(self, cmd, event, hud_key_original);
}
static void indicator_key_hook(id self, SEL cmd, id event)
{
	switching_key_hook(self, cmd, event, indicator_key_original);
}

static void
switching_key_install(void)
{
	static const struct switcher_method methods[] = {
		{"UIInputSwitcher", (IMP)base_key_hook, &base_key_original},
		{"UIInlineInputSwitcher", (IMP)inline_key_hook, &inline_key_original},
		{"UIHUDInputSwitcher", (IMP)hud_key_hook, &hud_key_original},
		{"UIIndicatorInputSwitcher", (IMP)indicator_key_hook, &indicator_key_original},
	};
	install_switcher_methods(methods, sizeof methods / sizeof methods[0], "handleSwitchingKeyEvent:");
}

/* In the keyboard's own process (which decides) and in the applications whose keyboard is traced. */
static unsigned
switcher_install(const char *name)
{
	unsigned hooked = 0;
	/* v273: the process's name is written by the first look only (below): the later looks are asked with "again", and
	 * until v272 they wrote it over the name, which the lines of the costs print */
	sel_currentInputMode = sel_registerName("currentInputMode");
	sel_enabledInputModeIdentifiers = sel_registerName("enabledInputModeIdentifiers");
	sel_activeInputModes = sel_registerName("activeInputModes");
	sel_activeUserSelectableInputModeIdentifiers = sel_registerName("activeUserSelectableInputModeIdentifiers");
	sel_lastUsedInputMode = sel_registerName("lastUsedInputMode");
	sel_nextInputModeToUse = sel_registerName("nextInputModeToUse");
	sel_availableInputModes = sel_registerName("availableInputModes");
	sel_setAvailableInputModes = sel_registerName("setAvailableInputModes:");
	sel_sharedInputModeController = sel_registerName("sharedInputModeController");
	sel_inputModeWithIdentifier = sel_registerName("inputModeWithIdentifier:");
	sel_hardwareLayout = sel_registerName("hardwareLayout");
	sel_isEmojiInputMode = sel_registerName("isEmojiInputMode");
	sel_containsObject = sel_registerName("containsObject:");
	sel_arrayByAddingObjectsFromArray = sel_registerName("arrayByAddingObjectsFromArray:");
	sel_arrayWithObjects_count = sel_registerName("arrayWithObjects:count:");
	const unsigned again = switcher_tries++;
	sel_view = sel_registerName("view");
	switching_key_install();   /* v275 */
	available_modes_install(); /* v276 */
	if (again == 0) {
		(void)snprintf(process_name, sizeof process_name, "%s", name ? name : "?");
		globe_classes(name ? name : "?");   /* v278 */
	}
	/* a method is wrapped once: on a later look the pointer of the original says whether it was (a second wrap would
	 * make the hook call itself) */
	if (!switcher_original) {
		hooked += trace_method("UIInputSwitcher", "inputModeIdentifierWithNextFlag:", false, (IMP)switcher_hook, (IMP *)&switcher_original);
	}
	if (!globe_action_original) {
		(void)trace_method("UIKeyboardLayoutStar", "continueFromInternationalActionForTouchUp:withActions:timestamp:interval:didLongPress:prevActions:executionContext:",
		    false, (IMP)globe_action_hook, (IMP *)&globe_action_original);
	}
	/* v274: the switcher's list of keyboards is made whole after the inline switcher and the view of the HUD's switcher
	 * load it again; said when one more of them is wrapped (a class may come at a later look), at most three times */
	const unsigned wrapped_before = (inline_reload_original ? 1u : 0u) + (view_reload_original ? 1u : 0u);
	if (!inline_reload_original) {
		(void)trace_method("UIInlineInputSwitcher", "reloadInputModes", false, (IMP)inline_reload_hook, (IMP *)&inline_reload_original);
	}
	if (!view_reload_original) {
		(void)trace_method("UIInputSwitcherView", "reloadInputModes", false, (IMP)view_reload_hook, (IMP *)&view_reload_original);
	}
	const unsigned wrapped = (inline_reload_original ? 1u : 0u) + (view_reload_original ? 1u : 0u);
	if (wrapped > wrapped_before && switcher_reload_said < 3) {
		switcher_reload_said++;
		(void)!emit_line(SAMPLE_PREFIX "switcher: the list of the switcher's keyboards is made whole after it is loaded again "
		    "(reloadInputModes of UIInlineInputSwitcher: %u; of UIInputSwitcherView, the list of the HUD's switcher: %u)",
		    inline_reload_original ? 1u : 0u, view_reload_original ? 1u : 0u);
	}
	/* the first look, a look every ten, and every look that finds the switcher is said (a look every second in the first
	 * thirty seconds would be thirty lines for nothing) */
	if (again % 10 == 0 || hooked) {
		(void)!emit_line(SAMPLE_PREFIX "switcher: in %s: %u of 1 methods of the globe's switcher are wrapped (the next keyboard is asked of "
		    "UIKit first; a keyboard that is enabled and selectable and missing from the switcher's list is added to it; look %u)", name, hooked,
		    again + 1);
	}
	return hooked;
}

/* Where the keyboard is not traced (the keyboard's own process): the controller's answer to the globe is logged too. */
static unsigned
globe_install(const char *name)
{
	const unsigned hooked = trace_method("UIKeyboardInputModeController", "nextInputModeInPreferenceListForTraits:updatePreference:skipEmoji:",
	    false, (IMP)next_mode_hook, (IMP *)&next_mode_original);
	(void)!emit_line(SAMPLE_PREFIX "keys: in %s: %u of 1 methods of the controller of the input modes are wrapped (the next input mode "
	    "the globe takes)", name, hooked);
	return hooked;
}

static unsigned
trace_install(const char *name)
{
	unsigned hooked = 0;
	sel_superview = sel_registerName("superview");
	sel_window = sel_registerName("window");
	sel_keyplaneName = sel_registerName("keyplaneName");
	sel_keyboardName = sel_registerName("keyboardName");
	sel_currentKeyplaneView = sel_registerName("currentKeyplaneView");
	sel_displayString = sel_registerName("displayString");
	sel_initialPoint = sel_registerName("initialPoint");
	sel_fingerID = sel_registerName("fingerID");
	sel_size = sel_registerName("size");
	sel_sizeDidChange = sel_registerName("sizeDidChange");
	sel_selfSizingChanged = sel_registerName("selfSizingChanged");
	sel_keyboardWidth = sel_registerName("keyboardWidth");
	sel_idiom = sel_registerName("idiom");
	sel_orientation = sel_registerName("orientation");
	sel_identifier = sel_registerName("identifier");
	sel_identifierWithLayouts = sel_registerName("identifierWithLayouts");
	sel_responds = sel_registerName("respondsToSelector:");
	sel_length = sel_registerName("length");
	sel_bytes = sel_registerName("bytes");
	sel_objectForKey = sel_registerName("objectForKey:");
	sel_longLong = sel_registerName("longLongValue");
	sel_doubleValue = sel_registerName("doubleValue");
	sel_isSplit = sel_registerName("isSplit");
	sel_isFloating = sel_registerName("isFloating");
	sel_isLinear = sel_registerName("isLinear");
	sel_bounds = sel_registerName("bounds");
	/* v262: the globe */
	sel_currentInputMode = sel_registerName("currentInputMode");
	sel_enabledInputModeIdentifiers = sel_registerName("enabledInputModeIdentifiers");
	sel_activeInputModes = sel_registerName("activeInputModes");
	sel_activeUserSelectableInputModeIdentifiers = sel_registerName("activeUserSelectableInputModeIdentifiers");
	sel_lastUsedInputMode = sel_registerName("lastUsedInputMode");
	sel_nextInputModeToUse = sel_registerName("nextInputModeToUse");
	hooked += trace_method("UIKeyboardLayoutStar", "layoutSubviews", false, (IMP)star_layout_hook, (IMP *)&star_layout_original);
	hooked += trace_method("UIKeyboardLayoutStar", "showKeyboardWithInputMode:renderConfig:inputTraits:screenTraits:splitTraits:", false,
	    (IMP)star_show_hook, (IMP *)&star_show_original);
	hooked += trace_method("UIKeyboardLayoutStar", "reloadKeyboardWithInputTraits:screenTraits:splitTraits:", false, (IMP)star_reload_hook,
	    (IMP *)&star_reload_original);
	hooked += trace_method("UIKeyboardLayoutStar", "changeToKeyplane:", false, (IMP)star_change_hook, (IMP *)&star_change_original);
	hooked += trace_method("UIKeyboardLayoutStar", "_didChangeKeyplaneWithContext:", false, (IMP)star_did_change_hook,
	    (IMP *)&star_did_change_original);
	hooked += trace_method("UIKeyboardLayoutStar", "keyHitTest:", false, (IMP)star_hit_hook, (IMP *)&star_hit_original);
	hooked += trace_method("UIKBScreenTraits", "initWithScreen:orientation:allowFloating:ignoreRemoteKeyboard:", false,
	    (IMP)traits_init_hook, (IMP *)&traits_init_original);
	hooked += trace_method("UIKeyboardLayoutStar", "keyboardSizeForInputMode:screenTraits:keyboardType:", true, (IMP)star_size_hook,
	    (IMP *)&star_size_original);
	hooked += trace_method("UIKeyboardLayoutStar", "setKeyplaneName:", false, (IMP)set_name_hook, (IMP *)&set_name_original);
	hooked += trace_method("UIKeyboard", "defaultSizeForInterfaceOrientation:", true, (IMP)default_size_hook,
	    (IMP *)&default_size_original);
	(void)snprintf(process_name, sizeof process_name, "%s", name ? name : "?");
	/* v262: the globe */
	hooked += trace_method("UIKeyboardInputModeController", "nextInputModeInPreferenceListForTraits:updatePreference:skipEmoji:", false,
	    (IMP)next_mode_hook, (IMP *)&next_mode_original);
	(void)!emit_line(SAMPLE_PREFIX "keys: in %s: %u of 11 methods of the keyboard are wrapped (read after UIKit's own work: "
	    "the traits of the screen, the size of the keyboard with its width raised to the screen's, the keyplanes asked for, "
	    "the input mode, the frames of the views, the keyplane changes, the keys hit, the next input mode the globe takes)",
	    name, hooked);
	return hooked;
}

/* ---------------------------------------------------------------- what a call into the kernel costs
 * v261.  In v260 the four busiest threads of the render server were found waiting, in mach_msg and in condvar waits,
 * in 1740 of 1778 looks at chance instants while they used 14.5 s of processor time: a thread that waits does not
 * use a processor, so the time went inside these calls, in the kernel.  Measured once in every process, on this
 * library's own thread (the process's own threads are not disturbed): what a call costs in wall time and in
 * processor time. */
#define SAMPLE_COST_TICK 12     /* the tick at which the calls are measured */

struct cost_line {
	const char *name;
	long calls;
	long long wall_us, cpu_us;
};

static long long
processor_us(void)
{
	thread_basic_info_data_t info;
	mach_msg_type_number_t words = THREAD_BASIC_INFO_COUNT;
	if (thread_info(mach_thread_self(), THREAD_BASIC_INFO, (thread_info_t)&info, &words) != KERN_SUCCESS) {
		return 0;
	}
	return (long long)info.user_time.seconds * 1000000LL + info.user_time.microseconds +
	    (long long)info.system_time.seconds * 1000000LL + info.system_time.microseconds;
}

/* v262: the time this thread used, the user's part and the kernel's apart, in microseconds. */
static void
thread_split(long long *user, long long *system)
{
	thread_basic_info_data_t info;
	mach_msg_type_number_t words = THREAD_BASIC_INFO_COUNT;
	if (thread_info(mach_thread_self(), THREAD_BASIC_INFO, (thread_info_t)&info, &words) != KERN_SUCCESS) {
		*user = 0;
		*system = 0;
		return;
	}
	*user = (long long)info.user_time.seconds * 1000000LL + info.user_time.microseconds;
	*system = (long long)info.system_time.seconds * 1000000LL + info.system_time.microseconds;
}

/* v262: the sum of values, the middle of them once sorted (the upper one of two) and the largest. */
static long long
sum_of(const long long *values, unsigned count)
{
	long long sum = 0;
	for (unsigned i = 0; i < count; ++i) {
		sum += values[i];
	}
	return sum;
}

static long long
median_of(long long *values, unsigned count, long long *largest)
{
	for (unsigned i = 1; i < count; ++i) {
		const long long value = values[i];
		unsigned j = i;
		while (j > 0 && values[j - 1] > value) {
			values[j] = values[j - 1];
			--j;
		}
		values[j] = value;
	}
	if (!count) {
		*largest = 0;
		return 0;
	}
	*largest = values[count - 1];
	return values[count / 2];
}

/* v262: a thread that only runs in user mode (it reads the clock of the comm page and adds): it ends when `until`
 * says, and reads its own time as the kernel counts it at the end. */
struct cost_spinner {
	pthread_t pthread;
	uint64_t until;          /* the moment of the clock at which it ends by itself (atomic) */
	uint64_t user, system;   /* its time in microseconds (atomic) */
};

static void *
cost_spin(void *parameter)
{
	struct cost_spinner *spinner = parameter;
	uint64_t rounds = 0;
	while (now_us() < __atomic_load_n(&spinner->until, __ATOMIC_RELAXED)) {
		rounds++;
	}
	long long user, system;
	thread_split(&user, &system);
	__atomic_store_n(&spinner->user, (uint64_t)user, __ATOMIC_RELAXED);
	__atomic_store_n(&spinner->system, (uint64_t)system, __ATOMIC_RELAXED);
	return (void *)(uintptr_t)rounds;
}

/* v262: the spinner stopped twenty times.  thread_suspend returns when the thread has left its core: at once when
 * the request reaches the core it runs on, or only when the thread comes into the kernel by itself (then a look of
 * the sampler never finds such a thread where it works). */
#define COST_STOPS 20

struct cost_stop {
	unsigned stops, user_code;
	long long user, system;
	long long us[COST_STOPS];
	char first[120];        /* the place of the first stop */
	char note[120];
};

/* Whether a place is the instruction after the call into the kernel (svc #0x80): where a thread that was stopped at
 * the return of a call is found.  The instruction is read from this process's own memory (the thread is one of its). */
static bool
after_kernel_call(uint64_t pc)
{
	uint32_t instruction = 0;
	if (pc < 4 || pc >= UINT64_C(0x800000000000)) {
		return false;
	}
	memcpy(&instruction, (const void *)(uintptr_t)(pc - 4), 4);
	return instruction == UINT32_C(0xd4001001);
}

static void
cost_stops(struct cost_stop *stop)
{
	*stop = (struct cost_stop){0, 0, -1, -1, {0}, "-", ""};
	struct cost_spinner spinner = {0, now_us() + 100000, 0, 0};
	if (pthread_create(&spinner.pthread, NULL, cost_spin, &spinner) != 0) {
		(void)snprintf(stop->note, sizeof stop->note, " (the thread could not be made)");
		return;
	}
	const thread_t target = pthread_mach_thread_np(spinner.pthread);
	const uint64_t give = now_us() + 2000;   /* it starts */
	while (now_us() < give) {
	}
	uint64_t mix = now_us();
	bool join = true;
	uint64_t first_pc = 0;
	for (unsigned i = 0; i < COST_STOPS; ++i) {
		const uint64_t asked = now_us();
		const kern_return_t held = thread_suspend(target);
		const uint64_t took = now_us() - asked;
		if (held != KERN_SUCCESS) {
			(void)snprintf(stop->note, sizeof stop->note, " (the request number %u did not hold it: the thread had ended; that "
			    "request waited %llu us)", i + 1, (unsigned long long)took);
			break;
		}
		stop->us[stop->stops++] = (long long)took;
		arm_thread_state64_t state;
		mach_msg_type_number_t words = ARM_THREAD_STATE64_COUNT;
		if (thread_get_state(target, ARM_THREAD_STATE64, (thread_state_t)&state, &words) == KERN_SUCCESS) {
			const uint64_t pc = frame_address(arm_thread_state64_get_pc(state));
			if (stop->stops == 1) {
				first_pc = pc;
			}
			if (!after_kernel_call(pc)) {
				stop->user_code++;
			}
		}
		if (thread_resume(target) != KERN_SUCCESS) {
			(void)snprintf(stop->note, sizeof stop->note, " (the thread was not let go again after the stop number %u)", stop->stops);
			join = false;
			break;
		}
		/* it runs for a millisecond or two before the next request */
		mix = now_us() + 700 + mix % 1300;
		while (now_us() < mix) {
		}
	}
	__atomic_store_n(&spinner.until, 0, __ATOMIC_RELAXED);
	if (join) {
		(void)pthread_join(spinner.pthread, NULL);
		stop->user = (long long)__atomic_load_n(&spinner.user, __ATOMIC_RELAXED);
		stop->system = (long long)__atomic_load_n(&spinner.system, __ATOMIC_RELAXED);
	}
	if (first_pc) {
		describe(first_pc, stop->first, sizeof stop->first);
	}
}

/* v262: rounds of the wake of another thread and its answer: the wall time of each round, in microseconds. */
static unsigned
cost_wake_rounds(mach_port_t port, mach_port_t reply, unsigned rounds, long long *us)
{
	unsigned answered = 0;
	for (unsigned i = 0; i < rounds; ++i) {
		struct { mach_msg_header_t header; mach_msg_trailer_t trailer; } message;
		memset(&message.header, 0, sizeof message.header);
		message.header.msgh_size = sizeof(mach_msg_header_t);
		message.header.msgh_remote_port = port;
		message.header.msgh_local_port = reply;
		message.header.msgh_bits = MACH_MSGH_BITS(MACH_MSG_TYPE_COPY_SEND, MACH_MSG_TYPE_MAKE_SEND_ONCE);
		const uint64_t asked = now_us();
		if (mach_msg(&message.header, MACH_SEND_MSG | MACH_RCV_MSG | MACH_RCV_TIMEOUT, sizeof(mach_msg_header_t),
		    sizeof message, reply, 1000, 0) != KERN_SUCCESS) {
			break;
		}
		us[answered++] = (long long)(now_us() - asked);
	}
	return answered;
}

/* v262: eight threads that only run in user mode at the lowest priority of service.  A thread of higher priority that
 * becomes runnable must take a core from one of them at once. */
#define COST_LOAD 8

struct cost_load {
	pthread_t pthreads[COST_LOAD];
	unsigned count;
	uint64_t until;          /* atomic: the moment at which they end by themselves */
};

static void *
cost_load_spin(void *parameter)
{
	struct cost_load *load = parameter;
	while (now_us() < __atomic_load_n(&load->until, __ATOMIC_RELAXED)) {
	}
	return NULL;
}

static void
cost_load_start(struct cost_load *load)
{
	*load = (struct cost_load){{0}, 0, now_us() + 600000};
	pthread_attr_t attribute;
	if (pthread_attr_init(&attribute) != 0) {
		return;
	}
	if (pthread_attr_set_qos_class_np(&attribute, QOS_CLASS_BACKGROUND, 0) == 0) {
		while (load->count < COST_LOAD && pthread_create(&load->pthreads[load->count], &attribute, cost_load_spin, load) == 0) {
			load->count++;
		}
	}
	(void)pthread_attr_destroy(&attribute);
	/* a moment for them to be running (or waiting for a core) */
	const uint64_t give = now_us() + 5000;
	while (now_us() < give) {
	}
}

static void
cost_load_end(struct cost_load *load)
{
	__atomic_store_n(&load->until, 0, __ATOMIC_RELAXED);
	for (unsigned i = 0; i < load->count; ++i) {
		(void)pthread_join(load->pthreads[i], NULL);
	}
	load->count = 0;
}

/* The other thread of the last measure: it waits for a message on its port and answers on the right that came. */
struct cost_answerer {
	pthread_t pthread;
	mach_port_t port;
};

static void *
cost_answer(void *parameter)
{
	struct cost_answerer *answerer = parameter;
	for (;;) {
		struct { mach_msg_header_t header; mach_msg_trailer_t trailer; } message;
		if (mach_msg(&message.header, MACH_RCV_MSG, 0, sizeof message, answerer->port, 0, 0) != KERN_SUCCESS) {
			break;
		}
		if (message.header.msgh_id == 0x70676f6e) {
			break;
		}
		/* the answer goes back on the send-once right that came with the request */
		message.header.msgh_bits = MACH_MSGH_BITS(MACH_MSG_TYPE_MOVE_SEND_ONCE, 0);
		message.header.msgh_local_port = MACH_PORT_NULL;
		message.header.msgh_size = sizeof(mach_msg_header_t);
		(void)mach_msg(&message.header, MACH_SEND_MSG, sizeof(mach_msg_header_t), 0, MACH_PORT_NULL, 0, 0);
	}
	return NULL;
}

static void
cost_of_calls(void)
{
	struct cost_line cost[6];
	unsigned count = 0;
	long long c0 = processor_us(), t0 = now_us();
	long n = 2000;
	for (long i = 0; i < n; ++i) {
		(void)getpid();
	}
	cost[count++] = (struct cost_line){"getpid", n, now_us() - t0, processor_us() - c0};

	c0 = processor_us();
	t0 = now_us();
	n = 500;
	for (long i = 0; i < n; ++i) {
		int value = 0;
		size_t size = sizeof value;
		(void)sysctlbyname("hw.ncpu", &value, &size, NULL, 0);
	}
	cost[count++] = (struct cost_line){"sysctlbyname", n, now_us() - t0, processor_us() - c0};

	mach_port_t mine = MACH_PORT_NULL;
	if (mach_port_allocate(mach_task_self(), MACH_PORT_RIGHT_RECEIVE, &mine) == KERN_SUCCESS) {
		(void)mach_port_insert_right(mach_task_self(), mine, mine, MACH_MSG_TYPE_MAKE_SEND);
		c0 = processor_us();
		t0 = now_us();
		n = 1000;
		for (long i = 0; i < n; ++i) {
			struct { mach_msg_header_t header; mach_msg_trailer_t trailer; } message;
			memset(&message, 0, sizeof message.header);
			message.header.msgh_size = sizeof(mach_msg_header_t);
			message.header.msgh_remote_port = mine;
			message.header.msgh_local_port = MACH_PORT_NULL;
			message.header.msgh_bits = MACH_MSGH_BITS(MACH_MSG_TYPE_COPY_SEND, 0);
			(void)mach_msg(&message.header, MACH_SEND_MSG | MACH_RCV_MSG | MACH_RCV_TIMEOUT, sizeof(mach_msg_header_t),
			    sizeof message, mine, 1000, 0);
		}
		cost[count++] = (struct cost_line){"a message sent and received by itself", n, now_us() - t0, processor_us() - c0};
	}

	c0 = processor_us();
	t0 = now_us();
	n = 1000;
	for (long i = 0; i < n; ++i) {
		thread_basic_info_data_t info;
		mach_msg_type_number_t words = THREAD_BASIC_INFO_COUNT;
		(void)thread_info(mach_thread_self(), THREAD_BASIC_INFO, (thread_info_t)&info, &words);
	}
	cost[count++] = (struct cost_line){"thread_info of itself", n, now_us() - t0, processor_us() - c0};

	c0 = processor_us();
	t0 = now_us();
	n = 100;
	for (long i = 0; i < n; ++i) {
		struct timespec pause = {0, 200 * 1000L};
		(void)nanosleep(&pause, NULL);
	}
	cost[count++] = (struct cost_line){"a sleep of 200 us", n, now_us() - t0, processor_us() - c0};

	/* v262: how the kernel counts the time of this thread: two milliseconds in user mode only, then five hundred
	 * calls into the kernel */
	long long spin_user = -1, spin_system = -1, calls_user = -1, calls_system = -1;
	{
		long long user0, system0, user1, system1;
		thread_split(&user0, &system0);
		const uint64_t until = now_us() + 2000;
		volatile uint64_t rounds = 0;
		while (now_us() < until) {
			rounds++;
		}
		thread_split(&user1, &system1);
		spin_user = user1 - user0;
		spin_system = system1 - system0;
		user0 = user1;
		system0 = system1;
		for (long i = 0; i < 500; ++i) {
			int value = 0;
			size_t size = sizeof value;
			(void)sysctlbyname("hw.ncpu", &value, &size, NULL, 0);
		}
		thread_split(&user1, &system1);
		calls_user = user1 - user0;
		calls_system = system1 - system0;
	}

	/* v262: the spinner stopped with the process otherwise quiet */
	struct cost_stop quiet, loaded;
	cost_stops(&quiet);

	/* the wake of another thread and its answer: two changes of thread a round.  Once as in v261, and once (v262)
	 * while eight threads run in user mode at the lowest priority of service, with the spinner stopped among them */
	long long other_us = -1;
	long long quiet_rounds[200], loaded_rounds[200];
	unsigned quiet_count = 0, loaded_count = 0;
	if (mine != MACH_PORT_NULL) {
		struct cost_answerer answerer = {0, MACH_PORT_NULL};
		if (mach_port_allocate(mach_task_self(), MACH_PORT_RIGHT_RECEIVE, &answerer.port) == KERN_SUCCESS) {
			(void)mach_port_insert_right(mach_task_self(), answerer.port, answerer.port, MACH_MSG_TYPE_MAKE_SEND);
		}
		if (answerer.port != MACH_PORT_NULL && pthread_create(&answerer.pthread, NULL, cost_answer, &answerer) == 0) {
			c0 = processor_us();
			quiet_count = cost_wake_rounds(answerer.port, mine, 200, quiet_rounds);
			cost[count++] = (struct cost_line){"the wake of another thread and its answer", (long)quiet_count,
			    sum_of(quiet_rounds, quiet_count), processor_us() - c0};
			struct cost_load load;
			cost_load_start(&load);
			loaded_count = cost_wake_rounds(answerer.port, mine, 200, loaded_rounds);
			cost_stops(&loaded);
			cost_load_end(&load);
			/* the other thread's processor time is read while it lives; then it is let go */
			thread_t other = pthread_mach_thread_np(answerer.pthread);
			thread_basic_info_data_t info;
			mach_msg_type_number_t words = THREAD_BASIC_INFO_COUNT;
			other_us = 0;
			if (thread_info(other, THREAD_BASIC_INFO, (thread_info_t)&info, &words) == KERN_SUCCESS) {
				other_us = ((long long)info.user_time.seconds * 1000000LL + info.user_time.microseconds +
				    (long long)info.system_time.seconds * 1000000LL + info.system_time.microseconds) / (quiet_count ? quiet_count : 1);
			}
			struct { mach_msg_header_t header; mach_msg_trailer_t trailer; } stop;
			memset(&stop.header, 0, sizeof stop.header);
			stop.header.msgh_size = sizeof(mach_msg_header_t);
			stop.header.msgh_remote_port = answerer.port;
			stop.header.msgh_id = 0x70676f6e;
			stop.header.msgh_bits = MACH_MSGH_BITS(MACH_MSG_TYPE_COPY_SEND, 0);
			(void)mach_msg(&stop.header, MACH_SEND_MSG | MACH_SEND_TIMEOUT, sizeof(mach_msg_header_t), 0, MACH_PORT_NULL, 1000, 0);
			(void)pthread_join(answerer.pthread, NULL);
		}
		if (answerer.port != MACH_PORT_NULL) {
			(void)mach_port_destruct(mach_task_self(), answerer.port, -1, 0);
		}
	}
	(void)mach_port_destruct(mach_task_self(), mine, -1, 0);

	char line[SAMPLE_LINE];
	int length = snprintf(line, sizeof line, SAMPLE_PREFIX "cost of a call in %s (wall us and processor us for one call):", process_name[0] ? process_name : "?");
	for (unsigned i = 0; i < count && length > 0 && (size_t)length < sizeof line; ++i) {
		length += snprintf(line + length, sizeof line - (size_t)length, " %s %.2f/%.2f;", cost[i].name,
		    (double)cost[i].wall_us / (cost[i].calls ? cost[i].calls : 1), (double)cost[i].cpu_us / (cost[i].calls ? cost[i].calls : 1));
	}
	if (length > 0 && (size_t)length < sizeof line) {
		length += snprintf(line + length, sizeof line - (size_t)length, " the other thread used %.2f us a round", (double)other_us);
		(void)!emit(line);
	}

	/* v262 */
	long long stop_largest = 0, loaded_stop_largest = 0, round_largest = 0, loaded_round_largest = 0;
	const long long stop_middle = median_of(quiet.us, quiet.stops, &stop_largest);
	const long long loaded_stop_middle = median_of(loaded.us, loaded.stops, &loaded_stop_largest);
	const long long round_middle = median_of(quiet_rounds, quiet_count, &round_largest);
	const long long loaded_round_middle = median_of(loaded_rounds, loaded_count, &loaded_round_largest);
	(void)!emit_line(SAMPLE_PREFIX "cost of a dispatch in %s: a thread that only runs in user mode was stopped %u times of %u "
	    "(thread_suspend returned after a median of %lld us and at most %lld us; %u of the stops found it in user code, the "
	    "first at %s; the thread used %lld us of user time and %lld of kernel time)%s, and %u times while %u threads run at the "
	    "lowest priority of service (median %lld us, at most %lld us; %u in user code, the first at %s)%s; a thread woken "
	    "answers after a median of "
	    "%lld us (at most %lld us) and with those threads running after a median of %lld us (at most %lld us); time as the "
	    "kernel counts it for this thread: 2 ms in user mode were %lld us of user time and %lld of kernel time, and 500 calls "
	    "of sysctlbyname %lld and %lld", process_name[0] ? process_name : "?", quiet.stops, COST_STOPS, stop_middle,
	    stop_largest, quiet.user_code, quiet.first, quiet.user, quiet.system, quiet.note, loaded.stops, loaded_count ? COST_LOAD : 0,
	    loaded_stop_middle, loaded_stop_largest, loaded.user_code, loaded.first, loaded.note, round_middle, round_largest,
	    loaded_round_middle, loaded_round_largest, spin_user, spin_system, calls_user, calls_system);
}

/* A chance number for the instants of the looks. */
static uint64_t
chance(void)
{
	static uint64_t state;
	if (!state) {
		state = now_us() | 1;
	}
	state ^= state << 13;
	state ^= state >> 7;
	state ^= state << 17;
	return state;
}

static void
looks(void)
{
	for (unsigned k = 0; k < watching_count; ++k) {
		look(&watching[k]);
	}
}

/* Waits until a moment of the monotonic clock. */
static void
wait_until(struct timespec when)
{
	/* Darwin has no clock_nanosleep: the time left is measured and slept (a sleep is never shorter than asked) */
	for (;;) {
		struct timespec now;
		clock_gettime(CLOCK_MONOTONIC, &now);
		const long left = (when.tv_sec - now.tv_sec) * 1000000000L + when.tv_nsec - now.tv_nsec;
		if (left <= 0) {
			return;
		}
		struct timespec pause = {left / 1000000000L, left % 1000000000L};
		(void)nanosleep(&pause, NULL);
	}
}

/* Moves a moment of the clock by some nanoseconds. */
static void
move(struct timespec *when, long nanoseconds)
{
	when->tv_nsec += nanoseconds;
	while (when->tv_nsec >= 1000000000L) {
		when->tv_nsec -= 1000000000L;
		++when->tv_sec;
	}
}

static void *
sampler(void *unused)
{
	const long tenth = 100 * 1000 * 1000L;
	(void)unused;
	self_port = mach_thread_self();
	struct timespec due;
	clock_gettime(CLOCK_MONOTONIC, &due);
	move(&due, tenth);
	unsigned tenths = 0;
	for (;;) {
		/* A tenth of a second runs from one deadline to the next (the looks and the tick take their time inside
		 * it).  Between ticks: two looks at every watched thread in each of the first eight tenths, at chance
		 * instants of the tenth.  (One look every hundred milliseconds falls at the same phase of the 120 Hz
		 * frames each time, and a thread that works in a burst at another phase is never seen busy: in v259 the
		 * render server's commit thread was found waiting in its run loop in 137 of 152 looks while it used
		 * 408 ms of the second.) */
		if (ticks >= SAMPLE_SKIP_SECONDS && watching_count && tenths < SAMPLE_LOOK_TENTHS) {
			struct timespec at = due;
			move(&at, (long)(chance() % 38) * 1000000L - tenth + 2 * 1000000L);
			wait_until(at);
			looks();
			move(&at, (long)(chance() % 38) * 1000000L + 48 * 1000000L);
			wait_until(at);
			looks();
		}
		wait_until(due);
		move(&due, tenth);
		if (++tenths >= 10) {
			/* the tick: what every thread used in the second that ended */
			tenths = 0;
			if (__atomic_load_n(&lines, __ATOMIC_RELAXED) >= SAMPLE_LINES) {
				break;
			}
			if (++ticks <= SAMPLE_SKIP_SECONDS) {
				continue;
			}
			if (ticks <= 6) {
				abort_chain();
			}
			tick(ticks);
			/* v270: the classes that were not there when the library was loaded are looked for again, once a second
			 * for the first thirty seconds */
			if (switcher_on && !switcher_hooked && ticks <= SAMPLE_SKIP_SECONDS + 30) {
				switcher_hooked = switcher_install("again") != 0;
			}
			/* the display link of the live wallpaper is looked for again too */
			if (wallpaper_on && !wallpaper_hooked && ticks <= SAMPLE_SKIP_SECONDS + 30) {
				wallpaper_hooked = wallpaper_install("again") != 0;
			}
			notice_report(ticks);
#ifdef PONG_SAMPLE_HOSTTEST
			if (ticks == 11) {
				ended_watch_test();   /* v263: the test of the race */
			}
#endif
			if (ticks == SAMPLE_COST_TICK) {
				cost_of_calls();
			}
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
		/* v268: the host test names no process (a list of one empty place): it is not asked */
		if (names[i] && !strcmp(name, names[i])) {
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
	static const char *const trace_names[] = { NULL };
	static const char *const idle_names[] = { NULL };
	/* v270: the program "late" makes the class of the switcher at run time: the look again runs there */
	static const char *const switcher_names[] = { "late", NULL };
	/* the program of the test is called as the extension of the phone */
	static const char *const wallpaper_names[] = { "MercuryPosterExtension" };
#else
	static const char *const notice_names[] = { "MobileNotes", "Preferences", "Freeform" };
	/* the passive report of the keyboard's host view: where the user sees the keyboard (Notes and Settings), and
	 * Reminders and Freeform (the look of v254 killed every application it ran in; these wrappers read a view's
	 * frame after UIKit set it, which no line has shown to be harmless on the phone until they run: a death right
	 * after the line that says the views are read for the first time would say so) */
	static const char *const probe_names[] = { "Reminders", "Freeform", "MobileNotes", "Preferences" };
	/* the keyboard is laid out, drawn and touched in the application that shows it */
	static const char *const trace_names[] = { "MobileNotes", "Preferences", "Reminders", "Freeform" };
	static const char *const idle_names[] = { "backboardd", "SpringBoard" };
	/* v269: the switcher of the globe: in the keyboard's own process and where the keyboard is traced.  v270: the classes
	 * of UIKit are not in kbd when this library is loaded there (nothing could be wrapped), so the hook is tried again
	 * in the first seconds; and the switcher is wrapped in InputUI (where the keyboard's own logic runs on this system)
	 * and in SpringBoard too. */
	static const char *const switcher_names[] = { "kbd", "InputUI", "SpringBoard", "MobileNotes", "Preferences", "Reminders", "Freeform" };
	/* v270: the live wallpaper of the lock screen (MercuryPosterExtension) renders every frame of its display link with
	 * 15.7 ms of GPU time: its frame rate is held at 10 a second. */
	static const char *const wallpaper_names[] = { "MercuryPosterExtension" };
#endif
	started_ms = now_ms();
	main_port = mach_thread_self();
	const char *name = getprogname();
	notice_on = named(name, notice_names, sizeof(notice_names) / sizeof(notice_names[0]));
	idle_on = named(name, idle_names, sizeof(idle_names) / sizeof(idle_names[0]));
	switcher_on = named(name, switcher_names, sizeof(switcher_names) / sizeof(switcher_names[0]));
	const bool probe_on = named(name, probe_names, sizeof(probe_names) / sizeof(probe_names[0]));
	const bool trace_on = named(name, trace_names, sizeof(trace_names) / sizeof(trace_names[0]));
#ifdef PONG_SAMPLE_HOSTTEST
	notice_on = true;
	const bool probe_always = true, trace_always = true;
#else
	const bool probe_always = false, trace_always = false;
#endif

	sel_retain = sel_registerName("retain");
	sel_name = sel_registerName("name");
	sel_UTF8String = sel_registerName("UTF8String");
	sel_frame = sel_registerName("frame");
	sel_subviews = sel_registerName("subviews");
	sel_count = sel_registerName("count");
	sel_objectAtIndex = sel_registerName("objectAtIndex:");
	sel_bounds = sel_registerName("bounds");
	sel_locationInView = sel_registerName("locationInView:");   /* v274 */
	sel_inputModes = sel_registerName("inputModes");           /* v274 */
	sel_addObject = sel_registerName("addObject:");            /* v274 */
	/* v273: the lines of an abort ask every object first; in a process where the keyboard is not traced this selector
	 * was never made */
	sel_responds = sel_registerName("respondsToSelector:");

	if (notice_on) {
		notice_install(name ? name : "?");
	}
	if (probe_on || probe_always) {
		(void)!probe_install(name ? name : "?");
	}
	if (trace_on || trace_always) {
		(void)!trace_install(name ? name : "?");
		switcher_hooked = switcher_install(name ? name : "?") != 0;
	} else if (switcher_on) {
		switcher_hooked = switcher_install(name ? name : "?") != 0;
		(void)!globe_install(name ? name : "?");
	}
	wallpaper_on = named(name, wallpaper_names, sizeof(wallpaper_names) / sizeof(wallpaper_names[0]));
	if (wallpaper_on) {
		wallpaper_hooked = wallpaper_install(name ? name : "?") != 0;
		wallpaper_rest_start();   /* v275 */
	}
	abort_install();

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
	(void)!emit_line(SAMPLE_PREFIX "in %s pid %d: every thread's time is read once a second; after a second in which the "
	    "process uses %d ms or more its %d busiest threads get sixteen looks each in the next second, at chance instants, "
	    "tallied by place (at most %u lines)", name ? name : "?", (int)getpid(), SAMPLE_THRESHOLD_MS, SAMPLE_TOP, SAMPLE_LINES);
}
