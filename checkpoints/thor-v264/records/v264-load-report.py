#!/usr/bin/env python3
"""load264.py <xnu-work>: run after brightness264.py.  bsd/kern/thor_load.h gets the load report of v264 for the time
the panel is off (at most 240 lines, one every ten seconds while it is off), and the framebuffer's power path tells
when the panel goes off and on.  The measuring loop of v252 becomes a function both reports use (its line does not
change).  Every anchor must be found exactly once."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
edits = []


def once(file, old, new):
    edits.append((file, old, new))


LOAD = 'bsd/kern/thor_load.h'
FB = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'

# ---------------------------------------------------------------- the head of the file
once(LOAD, ''' * proc_listpids does it. After a quiet second (no frame and no touch for 1.5 s) the next second only takes the
 * numbers again, so that its line is not the sum of a long quiet time. At most THOR_LOAD_LINES lines a boot; while
 * nothing is touched only every fifth second prints.
 *
''', ''' * proc_listpids does it. After a quiet second (no frame and no touch for 1.5 s) the next second only takes the
 * numbers again, so that its line is not the sum of a long quiet time. At most THOR_LOAD_LINES lines a boot; while
 * nothing is touched only every fifth second prints.
 *
 * v264: the time while the panel is off.  Nothing was printed then (no frame and no touch come), and the user says
 * the power management is not finished. The framebuffer's power path calls thor_load_panel_off() when the panel goes
 * off and thor_load_panel_on() when it is lit again; while it is off a thread call takes the same numbers every ten
 * seconds and prints the processes whose time grew (THOR LOAD V264), at most THOR_LOAD_OFF_LINES lines a boot.
 *
''')

# ---------------------------------------------------------------- the declarations
once(LOAD, '''extern void thor_load_tick(uint64_t frames, uint64_t touch);

''', '''extern void thor_load_tick(uint64_t frames, uint64_t touch);

/* v264: the framebuffer's power path tells when the panel goes off and on (the report of the time it is off). */
extern void thor_load_panel_off(void);
extern void thor_load_panel_on(void);

''')

# ---------------------------------------------------------------- the numbers
once(LOAD, '''#define THOR_LOAD_PERIOD_NS  UINT64_C(1000000000)
''', '''#define THOR_LOAD_OFF_SECONDS    10     /* v264: a line in so many seconds while the panel is off */
#define THOR_LOAD_OFF_LINES      240
#define THOR_LOAD_PERIOD_NS  UINT64_C(1000000000)
''')
once(LOAD, '''static int thor_load_pids[THOR_LOAD_PIDS];
static char thor_load_line[640];
''', '''static int thor_load_pids[THOR_LOAD_PIDS];
static char thor_load_line[640];
static struct thor_load_total thor_load_off_before[THOR_LOAD_PIDS];
static unsigned thor_load_off_before_count, thor_load_off_lines;
static uint64_t thor_load_off_went_off_ms, thor_load_off_reference_ms;
static thread_call_t thor_load_off_call;
static atomic_bool thor_load_off_on;          /* the panel is off */
static atomic_bool thor_load_off_pending;     /* the call is to come */
''')

# ---------------------------------------------------------------- the measuring loop is a function of its own
once(LOAD, '''static void
thor_load_sample(uint64_t frames, uint64_t touch)
{
	int * const pids = thor_load_pids;
	struct thor_load_row rows[THOR_LOAD_SHOWN];
	struct proc *walked;
	unsigned count = 0, shown = 0, after = 0;
''', '''/* Every process's user and system time is taken now and kept (thor_load_after) as the reference of the next
 * report. For each process that is in the reference table as well, the difference is put among the largest rows
 * when it is a millisecond or more, and is added to the sum. Returns how many processes were looked at. One caller
 * at a time (thor_load_busy): the tables are shared. */
static unsigned
thor_load_measure(const struct thor_load_total *reference, unsigned reference_count, struct thor_load_row *rows,
    unsigned *shown, uint64_t *sum_ns)
{
	int * const pids = thor_load_pids;
	struct proc *walked;
	unsigned count = 0, after = 0;

	proc_list_lock();
	LIST_FOREACH(walked, &allproc, p_list) {
		if (proc_is_shadow(walked)) {
			continue;
		}
		if (count == THOR_LOAD_PIDS) {
			break;
		}
		pids[count++] = proc_getpid(walked);
	}
	proc_list_unlock();

	for (unsigned i = 0; i < count; ++i) {
		proc_t held = proc_find(pids[i]);
		if (held == PROC_NULL) {
			continue;
		}
		const struct recount_times_mach times = recount_task_times(proc_task(held));
		char name[MAXCOMLEN + 1];
		strlcpy(name, held->p_comm, sizeof(name));
		const uint64_t used = times.rtm_user + times.rtm_system;
		proc_rele(held);
		if (after < THOR_LOAD_PIDS) {
			thor_load_after[after].pid = pids[i];
			thor_load_after[after].mach = used;
			++after;
		}
		const struct thor_load_total *seen = thor_load_seen(reference, reference_count, pids[i]);
		if (seen == NULL || used < seen->mach) {
			continue;
		}
		uint64_t ns = 0;
		absolutetime_to_nanoseconds(used - seen->mach, &ns);
		if (ns < 1000000) {
			continue;                        /* less than a millisecond */
		}
		*sum_ns += ns;
		thor_load_row(rows, shown, name, ns);
	}
	return after;
}

static void
thor_load_sample(uint64_t frames, uint64_t touch)
{
	struct thor_load_row rows[THOR_LOAD_SHOWN];
	unsigned shown = 0, after = 0;
''')

once(LOAD, '''	proc_list_lock();
	LIST_FOREACH(walked, &allproc, p_list) {
		if (proc_is_shadow(walked)) {
			continue;
		}
		if (count == THOR_LOAD_PIDS) {
			break;
		}
		pids[count++] = proc_getpid(walked);
	}
	proc_list_unlock();

	for (unsigned i = 0; i < count; ++i) {
		proc_t held = proc_find(pids[i]);
		if (held == PROC_NULL) {
			continue;
		}
		const struct recount_times_mach times = recount_task_times(proc_task(held));
		char name[MAXCOMLEN + 1];
		strlcpy(name, held->p_comm, sizeof(name));
		const uint64_t used = times.rtm_user + times.rtm_system;
		proc_rele(held);
		if (after < THOR_LOAD_PIDS) {
			thor_load_after[after].pid = pids[i];
			thor_load_after[after].mach = used;
			++after;
		}
		const struct thor_load_total *before = thor_load_seen(thor_load_before, thor_load_before_count, pids[i]);
		if (!fresh || before == NULL || used < before->mach) {
			continue;
		}
		uint64_t ns = 0;
		absolutetime_to_nanoseconds(used - before->mach, &ns);
		if (ns < 1000000) {
			continue;                        /* less than a millisecond */
		}
		sum_ns += ns;
		thor_load_row(rows, &shown, name, ns);
	}
''', '''	/* With numbers about a second old every process is compared; after a quiet time the numbers are only taken. */
	after = thor_load_measure(thor_load_before, fresh ? thor_load_before_count : 0, rows, &shown, &sum_ns);
''')

# ---------------------------------------------------------------- v264: the time the panel is off
once(LOAD, '''	thor_load_sample(frames, touch);
	__atomic_store_n(&thor_load_busy, false, __ATOMIC_RELEASE);
}

''', '''	thor_load_sample(frames, touch);
	__atomic_store_n(&thor_load_busy, false, __ATOMIC_RELEASE);
}

/* ---- v264: the report while the panel is off ---------------------------------------------- */

static void thor_load_off_run(void *, void *);

static void
thor_load_off_arm(void)
{
	uint64_t deadline = 0;
	if (!thor_load_off_call || atomic_exchange(&thor_load_off_pending, true)) return;
	clock_interval_to_deadline(THOR_LOAD_OFF_SECONDS, NSEC_PER_MSEC, &deadline);
	(void)thread_call_enter_delayed(thor_load_off_call, deadline);
}

static void
thor_load_off_run(void *parameter, __unused void *result)
{
	struct thor_load_row rows[THOR_LOAD_SHOWN];
	unsigned shown = 0;
	uint64_t sum_ns = 0, ns = 0;

	(void)parameter;
	atomic_store(&thor_load_off_pending, false);
	if (atomic_load(&thor_load_off_on) && !__atomic_exchange_n(&thor_load_busy, true, __ATOMIC_ACQ_REL)) {
		absolutetime_to_nanoseconds(mach_absolute_time(), &ns);
		const uint64_t ms = ns / 1000000;
		const unsigned after = thor_load_measure(thor_load_off_before, thor_load_off_before_count, rows, &shown, &sum_ns);
		if (thor_load_off_before_count != 0 && shown != 0 && thor_load_off_lines < THOR_LOAD_OFF_LINES) {
			char * const line = thor_load_line;
			int at = snprintf(line, sizeof(thor_load_line), "THOR LOAD V264: %llu.%03llu s: the panel is off %llu s; the %llu s before: ",
			    (unsigned long long)(ms / 1000), (unsigned long long)(ms % 1000),
			    (unsigned long long)((ms - thor_load_off_went_off_ms) / 1000),
			    (unsigned long long)((ms - thor_load_off_reference_ms) / 1000));
			for (unsigned i = 0; i < shown && at > 0 && (size_t)at < sizeof(thor_load_line); ++i) {
				at += snprintf(line + at, sizeof(thor_load_line) - (size_t)at, "%s%s %llu", i ? ", " : "", rows[i].name,
				    (unsigned long long)(rows[i].ns / 1000000));
			}
			if (at > 0 && (size_t)at < sizeof(thor_load_line)) {
				at += snprintf(line + at, sizeof(thor_load_line) - (size_t)at, "; all processes %llu ms\\n",
				    (unsigned long long)(sum_ns / 1000000));
			}
			if (at > 0) {
				printf("%.*s", (int)strnlen(line, sizeof(thor_load_line)), line);
				++thor_load_off_lines;
			}
		}
		/* These numbers are the next line's reference. */
		memcpy(thor_load_off_before, thor_load_after, after * sizeof(thor_load_off_before[0]));
		thor_load_off_before_count = after;
		thor_load_off_reference_ms = ms;
		__atomic_store_n(&thor_load_busy, false, __ATOMIC_RELEASE);
	}
	/* Again in ten seconds while the panel is off. */
	if (atomic_load(&thor_load_off_on)) thor_load_off_arm();
}

void
thor_load_panel_off(void)
{
	absolutetime_to_nanoseconds(mach_absolute_time(), &thor_load_off_went_off_ms);
	thor_load_off_went_off_ms /= 1000000;
	if (!thor_load_off_call) {
		thor_load_off_call = thread_call_allocate_with_options(thor_load_off_run, NULL, THREAD_CALL_PRIORITY_LOW,
		    THREAD_CALL_OPTIONS_ONCE);
	}
	/* The first call only takes the reference; the second one prints. */
	thor_load_off_before_count = 0;
	atomic_store(&thor_load_off_on, true);
	printf("THOR LOAD V264: the panel is off; a line every ten seconds while it is\\n");
	thor_load_off_arm();
}

void
thor_load_panel_on(void)
{
	if (atomic_exchange(&thor_load_off_on, false)) {
		printf("THOR LOAD V264: the panel is on again; %u lines were printed while it was off\\n", thor_load_off_lines);
	}
	thor_load_off_before_count = 0;
}

''')

# ---------------------------------------------------------------- the framebuffer's power path
once(FB, '''	if (!off) AppleARMBacklight::panelOn();   /* v264: the panel is lit again: its level is written once more */
''', '''	/* v264: the load report of the time the panel is off; the panel's level is written once more when it is lit again */
	if (off) thor_load_panel_off(); else { thor_load_panel_on(); AppleARMBacklight::panelOn(); }
''')


def apply():
    pending = {}
    for file, old, new in edits:
        text = pending.get(file)
        if text is None:
            text = (root / file).read_text()
        assert text.count(old) == 1, (file, text.count(old), old[:80])
        pending[file] = text.replace(old, new)
    for file, text in pending.items():
        (root / file).write_text(text)
        print('edited', file)
    check()


def check():
    ok = True
    for file, old, new in edits:
        if (root / file).read_text().count(new) != 1:
            print('MISSING in', file, ':', new[:80].rstrip())
            ok = False
    print('check:', 'ok' if ok else 'FAILED')
    return ok


if __name__ == '__main__':
    mode = sys.argv[2]
    if mode == 'apply':
        apply()
    sys.exit(0 if check() else 1)
