#!/usr/bin/env python3
"""edit-sampler-test-275.py <run.sh> <MercuryPosterExtension.m>: the host test of the sampler for v275 (exact anchors; a
second run refuses).  The program of the live wallpaper stays six seconds longer: the test gives the library its own answer
to the question of the phone's kernel (pong_sample_host_touch_idle_answer, which only the test's build of the library has):
four seconds since the last touch, and the link rests at two frames a second; a wide range asked then is held at two as
well; a touch brings ten back.  In the test the rest comes after three seconds without a touch (fifteen on the phone)."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'three seconds after the last touch' not in s, 'run.sh in place'
Q = "'\"'\"'"          # an apostrophe inside a single-quoted word of a shell script


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


edit('''test "$(wc -l < "$work/out6" | tr -d ' ')" = 3
''', '''has6 '4 three seconds after the last touch: the link holds (2, 2, 2)'
has6 '5 a wide range asked while the wallpaper rests: asked (2, 60, 30); the link now holds (2, 2, 2)'
has6 '6 three seconds after a touch: the link holds (10, 10, 10)'
test "$(wc -l < "$work/out6" | tr -d ' ')" = 6
''')
edit('''echo "== wallpaper: exit status 0; the live wallpaper's display link is held at 10 frames a second (60 to 120 asked: 10 given; a range already low stays; a wide range keeps its minimum and takes 10)"
''', '''# v275: nobody touches the phone for four seconds: the link rests at two frames a second, a range asked then is held at two
# as well, and a touch brings ten back (the thread of the library asks once a second)
has_fixed6 'Pong Sample: v263: wallpaper: a thread of this process lets the live wallpaper rest at 2 a second after 3 s without a touch'
has_fixed6 'Pong Sample: v263: wallpaper: nobody has touched the phone (4000 ms since the last touch): the live wallpaper'"'"'s frame rate range is made (2, 2, 2)'
has_fixed6 'Pong Sample: v263: wallpaper: the live wallpaper'"'"'s frame rate range (minimum 2, maximum 60, preferred 30) is made (2, 2, 2)'
has_fixed6 'Pong Sample: v263: wallpaper: a touch came (0 ms since the last touch): the live wallpaper'"'"'s frame rate range is made (10, 10, 10)'
test "$(grep -c 'frame rate range is made (' "$work/fixed6")" = 2
test "$(grep -c 'is made (' "$work/fixed6")" = 6
test "$(grep -c 'wallpaper:' "$work/fixed6")" = 8
echo "== wallpaper: exit status 0; the live wallpaper's display link is held at 10 frames a second (60 to 120 asked: 10 given; a range already low stays; a wide range keeps its minimum and takes 10); (v275) it rests at 2 after three seconds without a touch, a range asked then is held at 2, a touch brings 10 back"
''')
p.write_text(s)

m = Path(sys.argv[2])
t = m.read_text()
assert 'host_answer' not in t, 'MercuryPosterExtension.m in place'


def editm(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:80])
    t = t.replace(old, new)


editm('''#import <Foundation/Foundation.h>
''', '''#import <Foundation/Foundation.h>
#include <dlfcn.h>
''')
editm('''static PongTestDisplayLink *poster_link;
''', '''static PongTestDisplayLink *poster_link;

/* v275: the test's answer to the library's question (on the phone the kernel's kern.thor_touch_idle_ms): how long nobody
   has touched the phone.  The program hands it to the library below (the library's test build has the way in). */
static uint32_t host_idle_ms = 0;
static uint32_t host_answer(void) { return host_idle_ms; }

static void print_range(const char *what)
{
	PongFrameRateRange now = poster_link.preferredFrameRateRange;
	printf("%s: the link holds (%.0f, %.0f, %.0f)\\n", what, now.minimum, now.maximum, now.preferred);
}
''')
editm('''	@autoreleasepool {
		poster_link = [[PongTestDisplayLink alloc] init];
		set_range(60, 120, 120, "1 the lock screen's live wallpaper");''', '''	@autoreleasepool {
		poster_link = [[PongTestDisplayLink alloc] init];
		/* from now on the library's thread asks this answer */
		void (*give)(uint32_t (*)(void)) = dlsym(RTLD_DEFAULT, "pong_sample_host_touch_idle_answer");
		if (!give) {
			printf("the library has no pong_sample_host_touch_idle_answer\\n");
			return 2;
		}
		give(host_answer);
		set_range(60, 120, 120, "1 the lock screen's live wallpaper");''')
editm('''		set_range(2, 60, 30, "3 a wide range");
	}
	return 0;''', '''		set_range(2, 60, 30, "3 a wide range");
		/* v275: nobody touches the phone for four seconds: the link rests at two frames a second; a range asked then is
		 * held at two as well; a touch brings ten back */
		host_idle_ms = 4000;
		sleep(3);
		print_range("4 three seconds after the last touch");
		set_range(2, 60, 30, "5 a wide range asked while the wallpaper rests");
		host_idle_ms = 0;
		sleep(3);
		print_range("6 three seconds after a touch");
	}
	return 0;''')
editm('''   process at 10 a second.  The program prints the ranges the stand-in is given. */''',
       '''   process at 10 a second; (v275) at 2 a second after three seconds without a touch, and at 10 again at the first touch.
   The program prints the ranges the stand-in is given. */''')
m.write_text(t)
print('host test edited')
