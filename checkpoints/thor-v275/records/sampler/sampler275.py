#!/usr/bin/env python3
"""sampler275.py <sample263.c>: the live wallpaper rests when nobody touches the phone (exact anchors; a second run finds its
edits in place).

On v273's second session (2026-12-02 09:50 to 10:17) the phone lay on its lock screen for 27 minutes with the live
wallpaper at ten frames a second and was touched in one second of them: for that alone the system used a third of a
second of processor time a second (the kernel's GPU path 156 ms, the render server 118), beside the GPU at its fixed
level.  A thread of the poster extension asks the kernel once a second how long nobody has touched the phone nor lit
its panel (kern.thor_touch_idle_ms, v275); after fifteen seconds it holds the link at two frames a second, and at the
first touch at ten again.  A kernel that has no such number (before v275) ends the thread: nothing changes.  Only the
poster extension gets the thread; in every other process the code is not reached."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'wallpaper_rest_start' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


edit('''static bool wallpaper_on, wallpaper_hooked;
static unsigned wallpaper_tries;
''', '''static bool wallpaper_on, wallpaper_hooked;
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
static bool wallpaper_resting;
static unsigned wallpaper_rest_reports;
static uint32_t (*wallpaper_touch_idle_ms)(void);
#ifdef PONG_SAMPLE_HOSTTEST
static uint32_t host_no_touch_answer(void) { return 0; }   /* until the test's program gives its own answer */
/* The test's program gives its answer (on the phone the kernel's number) through this, which the phone's library has not. */
void pong_sample_host_touch_idle_answer(uint32_t (*answer)(void)) { wallpaper_touch_idle_ms = answer; }
#endif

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
wallpaper_hold(float hz, const char *why, uint32_t idle)
{
	const float minimum = hz, maximum = hz, preferred = hz;
	wallpaper_rate_original(wallpaper_link, wallpaper_rate_command, minimum, maximum, preferred);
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
		sleep(1);
		if (!wallpaper_touch_idle_ms) {
			return NULL;
		}
		const uint32_t idle = wallpaper_touch_idle_ms();
		if (idle == UINT32_MAX) {
			(void)!emit_line(SAMPLE_PREFIX "wallpaper: this kernel does not say how long nobody has touched the phone (kern.thor_touch_idle_ms): "
			    "the live wallpaper runs at %.0f a second all the time", (double)SAMPLE_WALLPAPER_HZ);
			return NULL;
		}
		if (!wallpaper_link || !wallpaper_rate_original) {
			continue;
		}
		const bool rest = idle >= SAMPLE_WALLPAPER_REST_AFTER_S * 1000u;
		if (rest == wallpaper_resting) {
			continue;
		}
		wallpaper_resting = rest;
		wallpaper_hold(rest ? SAMPLE_WALLPAPER_REST_HZ : SAMPLE_WALLPAPER_HZ, rest ? "nobody has touched the phone" : "a touch came", idle);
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
''')

edit('''	const float asked[3] = {minimum, maximum, preferred};
	if (maximum > SAMPLE_WALLPAPER_HZ) maximum = SAMPLE_WALLPAPER_HZ;
	if (preferred > SAMPLE_WALLPAPER_HZ) preferred = SAMPLE_WALLPAPER_HZ;
	if (minimum > maximum) minimum = maximum;
	wallpaper_rate_original(self, command, minimum, maximum, preferred);
''', '''	const float asked[3] = {minimum, maximum, preferred};
	const float ceiling = wallpaper_resting ? SAMPLE_WALLPAPER_REST_HZ : SAMPLE_WALLPAPER_HZ;
	if (maximum > ceiling) maximum = ceiling;
	if (preferred > ceiling) preferred = ceiling;
	if (minimum > maximum) minimum = maximum;
	wallpaper_rate_original(self, command, minimum, maximum, preferred);
	if (self != wallpaper_link) {              /* v275: the link of the wallpaper is kept (retained) for the thread that lets it rest */
		wallpaper_sel_retain = sel_registerName("retain");
		wallpaper_sel_release = sel_registerName("release");
		((void (*)(id, SEL))objc_msgSend)(self, wallpaper_sel_retain);
		if (wallpaper_link) {
			((void (*)(id, SEL))objc_msgSend)(wallpaper_link, wallpaper_sel_release);
		}
		wallpaper_link = self;
		wallpaper_rate_command = command;
	}
''')

edit('''	if (wallpaper_on) {
		wallpaper_hooked = wallpaper_install(name ? name : "?") != 0;
	}
	abort_install();
''', '''	if (wallpaper_on) {
		wallpaper_hooked = wallpaper_install(name ? name : "?") != 0;
		wallpaper_rest_start();   /* v275 */
	}
	abort_install();
''')
p.write_text(s)
print('sampler: the live wallpaper rests')
