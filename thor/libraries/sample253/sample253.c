/* SPDX-License-Identifier: MIT */
/* Pong sample v253: where the processor time of a busy process goes, thread by thread, with the stacks.
 *
 * Why (the log of v252, 2026-11-29).  THOR LOAD V252 names the processes: with a touch the machine spends 2.7 to
 * 3.9 processor-seconds a second (kernel_task 775 ms, backboardd 668, SpringBoard 200, the app in front 1.0 to 1.5 s
 * when the keyboard is up); with nothing touched the render server still makes 27 to 33 frames a second at 1.2 to
 * 1.7 processor-seconds a second, and in Notes with the keyboard up, nothing touched, Notes burns 1.0 to 1.5 s a
 * second for ten frames.  No line said in which threads, or in what code.  The log capture (libpong-logcap-v247)
 * takes the tail of each process's own log; what redraws is not logged by Apple's frameworks.
 *
 * What this library does.  The kernel puts it into the render server, SpringBoard, the keyboard, Settings, Notes,
 * Freeform, InputUI and the shortcut runner.  A thread of its own looks once a second at every thread of the process
 * (thread_info: user and system time), adds what each used in that second, and when the process used 200 ms or more
 * it stops the four busiest threads one after the other just long enough to read their registers and frame records
 * (nothing else runs in this library while one of them is stopped, so no lock of the process is waited for), lets
 * them run again, and then names the frames: "Image+0x1234", or "Image!symbol+0x1c" where dladdr knows the symbol
 * (the main executable and the libraries that are not in the shared cache).  One line says the second (the time
 * since the library was loaded, the process's processor time, its threads), then one line or more for each thread:
 * its number, its identifier, whether it is the main thread, its name as pthread knows it, its time in that second,
 * and its stack, innermost frame first.
 *
 * Limits: every qualifying second is sampled for the first 30 samples, then one in five; at most 2000 lines a process
 * in one boot; the first three seconds after the library is loaded are not looked at.  The kernel takes the lines
 * under their own prefix and budget (PONG SAMPLE <process>[pid]: Pong Sample: v253: ...).
 *
 * Needs libSystem only.  Host test: hosttest/run.sh (compiled with PONG_SAMPLE_HOSTTEST: the lines go to the error
 * output).
 */
#include <dlfcn.h>
#include <inttypes.h>
#include <mach/arm/thread_status.h>
#include <mach/mach.h>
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

#define SAMPLE_PREFIX "Pong Sample: v253: "
#define SAMPLE_THREADS 160      /* the threads a process may have for every one to be followed */
#define SAMPLE_FRAMES 32        /* frame records of one stack */
#define SAMPLE_TOP 4            /* the busiest threads of a second */
#define SAMPLE_LINES 2000       /* lines a process may report in one boot */
#define SAMPLE_ROOM (1 + SAMPLE_TOP * 4)   /* lines one sample needs at most */
#define SAMPLE_THRESHOLD_MS 200 /* a second in which the process used this much is looked at */
#define SAMPLE_DENSE 30         /* qualifying seconds each sampled; then one in five */
#define SAMPLE_SKIP_SECONDS 3   /* the start of the process is not looked at (none in the Mac test) */
#ifdef PONG_SAMPLE_HOSTTEST
#undef SAMPLE_SKIP_SECONDS
#define SAMPLE_SKIP_SECONDS 0
#endif
#define SAMPLE_LINE 1000        /* the kernel's channel takes 1023 bytes and prints the line itself */
#define SAMPLE_STACK_SPAN (8 * 1024 * 1024)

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

/* "Image!symbol+0x1c" when dladdr knows an exported symbol at or below the address, else "Image+0x1234". */
static void
describe(uint64_t address, char *out, size_t capacity)
{
	Dl_info info = {0};
	if (dladdr((const void *)(uintptr_t)address, &info) && info.dli_fname && info.dli_fbase) {
		const char *image = base_name(info.dli_fname);
		if (info.dli_sname && (uint64_t)info.dli_saddr <= address && strlen(info.dli_sname) < 96) {
			snprintf(out, capacity, "%.40s!%.96s+0x%" PRIx64, image, info.dli_sname,
			    address - (uint64_t)info.dli_saddr);
			return;
		}
		snprintf(out, capacity, "%.40s+0x%" PRIx64, image, address - (uint64_t)info.dli_fbase);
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
			used = (user + system) - (slot->user_ms + slot->system_ms);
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
	}
	return NULL;
}

__attribute__((constructor))
static void
sample_start(void)
{
	started_ms = now_ms();
	main_port = mach_thread_self();
	const char *name = getprogname();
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
