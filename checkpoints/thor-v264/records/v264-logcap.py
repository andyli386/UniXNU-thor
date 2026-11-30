#!/usr/bin/env python3
"""mklogcap264.py, run in the device repository with -I: the log capture library of v264 from the one of v247
(thor/libraries/logcap/logcap264.c, build-logcap264.sh, hosttest/main264.c, hosttest/run264.sh).

What changes: SpringBoard is in a third mode, MODE_STABILITY: it keeps its last forty lines and tells them, with the
signal, the registers and the frames, when it dies (as the processes of crash mode do), and it passes on at once the
lines with a word of stability (at most 80 a start); its os_log is mirrored for 1800 s instead of 240 (in the log of
v261 the desktop was restarted at 250.5 s and nothing of the process was captured any more).  The other processes
keep their policy value for value."""
from pathlib import Path

here = Path('thor/libraries/logcap')
s = (here / 'logcap247.c').read_text()
assert 'MODE_STABILITY' not in s and 'log v251: capturing' in s


def rep(old, new, n=1):
    global s
    assert s.count(old) == n, (s.count(old), old[:80])
    s = s.replace(old, new)


rep('/* SPDX-License-Identifier: MIT */\n/* Pong log capture v247: v246 with',
    '''/* SPDX-License-Identifier: MIT */
/* Pong log capture v264 (Thor, 2026-12-01; the file is new: the kernel's macros name v264): the desktop gets a
 * third mode, MODE_STABILITY.  In the log of v261 SpringBoard was restarted by SBRestartManager at 250.5 s and
 * nothing of the process was in the log: its os_log had been mirrored for 240 s only, and its last lines are not
 * kept in keyword mode.  In the new mode the process keeps its last 40 lines and passes them on with the signal,
 * the registers and the frames when it dies, exactly as the processes of crash mode do (the fatal signal handlers
 * are armed again two seconds after the start and when the first line comes), and it passes on at once, at most 80
 * lines a start, the lines with a word of stability: terminat, exception, assert, abort, fatal, crash, signal,
 * restart, watchdog, unrespons, hang.  The indicator words of crash mode (error, fail, invalid, nil, ...) are too
 * many in the desktop for a window of half an hour, and every line passed on takes a place in the kernel's log.
 * SpringBoard's os_log is mirrored for 1800 s.  The other processes keep the policy of v247 value for value (their
 * entries end with a 0 for the new field).
 * The prefix of every line passed on stays 'Pong Probe: log v247 ': the kernel's channel and the reading
 * instructions know it.
 * Nothing of it has run on the phone at the time of writing. */

/* Pong log capture v247: v246 with''')
rep('enum { MODE_KEYWORDS = 1, MODE_CRASH = 2 };', 'enum { MODE_KEYWORDS = 1, MODE_CRASH = 2, MODE_STABILITY = 4 };')
rep('''	unsigned verbose_seconds;    /* ... for at most so many seconds (0: no such window) */
''', '''	unsigned verbose_seconds;    /* ... for at most so many seconds (0: no such window) */
	unsigned stability_lines;    /* v264: lines with a word of stability (mode 4; 0: none) */
''')
import re
# every policy of v247 gets the new field: 0, no lines of stability (the values are v247's)
s, entries = re.subn(r'(\n\t\{ "[^"]+", [^{}]*?, \d+, \d+, \d+, \d+, \d+) \},', r'\1, 0 },', s)
assert entries == 12, entries
rep('''	{ "SpringBoard", MODE_KEYWORDS, 900, 300, 240, 0, 0, 0 },
''', '''	/* v264: the last 40 lines are kept and told at its death; 80 lines with a word of stability; os_log mirrored
	 * for half an hour (240 s before: the desktop's restart at 250.5 s in the log of v261 was not seen). */
	{ "SpringBoard", MODE_KEYWORDS | MODE_STABILITY, 900, 300, 1800, 0, 0, 80 },
''')
rep('''"mtlcompute", "pipeline", "function", "library",
};
''', '''"mtlcompute", "pipeline", "function", "library",
};
/* v264: what tells of a desktop that dies or is restarted.  In lower case, as the other lists. */
static const char *const stability_words[] = {
	"terminat", "exception", "assert", "abort", "fatal", "crash", "signal", "restart", "watchdog", "unrespons", "hang",
};
''')
rep('''static unsigned passed, other_passed, verbose_passed;
''', '''static unsigned passed, other_passed, verbose_passed, stability_passed;
''')
rep('''	if (me->mode & MODE_CRASH) {
		/* Always remember the last lines: they tell what led to the crash. */
''', '''	if (me->mode & (MODE_CRASH | MODE_STABILITY)) {
		/* Always remember the last lines: they tell what led to the crash. */
''')
rep('''		if (!keep && contains(line, bytes, indicators, sizeof indicators / sizeof indicators[0]) &&
''', '''		if (me->mode & MODE_STABILITY) {
			/* v264: only the words of stability, and few of them: every line takes a place in the kernel's log. */
			if (!keep && contains(line, bytes, stability_words, sizeof stability_words / sizeof stability_words[0]) &&
			    __atomic_load_n(&stability_passed, __ATOMIC_RELAXED) < me->stability_lines) {
				__atomic_add_fetch(&stability_passed, 1U, __ATOMIC_RELAXED);
				keep = true;
			}
		} else if (!keep && contains(line, bytes, indicators, sizeof indicators / sizeof indicators[0]) &&
''')
assert s.count('!(me->mode & MODE_CRASH)') == 1 and s.count('\tif (me->mode & MODE_CRASH) {\n\t\tcache_slide') == 1
s = s.replace('!(me->mode & MODE_CRASH)', '!(me->mode & (MODE_CRASH | MODE_STABILITY))')
s = s.replace('\tif (me->mode & MODE_CRASH) {\n\t\tcache_slide', '\tif (me->mode & (MODE_CRASH | MODE_STABILITY)) {\n\t\tcache_slide')
rep('"Pong Probe: log v251: capturing the error output of %s (mode %d, up to %u and %u lines, %u s, os_log %s%s)"',
    '"Pong Probe: log v264: capturing the error output of %s (mode %d, up to %u and %u lines, %u s, os_log %s%s)"')
(here / 'logcap264.c').write_text(s)

# ---------------------------------------------------------------- the build script
b = (here / 'build-logcap247.sh').read_text()
assert b.count('libpong-logcap-v247.dylib') == 1 and b.count('logcap247.c') == 2, (b.count('libpong-logcap-v247.dylib'), b.count('logcap247.c'))
b = b.replace('# Build the log capture library that the v245 kernel puts into SpringBoard, backboardd, PosterBoard,\n'
              '# CollectionsPoster, PowerUIAgent, Freeform and kbd (logcap247.c).  It needs nothing but libSystem.',
              '# Build the log capture library of v264 that the kernel puts into SpringBoard, backboardd, PosterBoard,\n'
              '# CollectionsPoster, PowerUIAgent, Freeform, kbd, InputUI, MessagesBlastDoorService, WeatherPoster,\n'
              '# MercuryPosterExtension and LegacyPoster (logcap264.c).  It needs nothing but libSystem.')
b = b.replace('libpong-logcap-v247.dylib', 'libpong-logcap-v264.dylib').replace('logcap247.c', 'logcap264.c')
assert 'v247' not in b.replace('v245 kernel', '')
(here / 'build-logcap264.sh').write_text(b)

# ---------------------------------------------------------------- the host test
m = (here / 'hosttest/main247.c').read_text()
assert m.count('\tfprintf(stderr, "noise: a line about nothing at all\\n");\n') == 1 and 'name, "SpringBoard"' not in m
m = m.replace('/* Host test of the log capture library v245 (compiled for this Mac under several process names).',
              '/* Host test of the log capture library v264 (main247.c with the desktop\'s lines of v264; compiled for this Mac\n'
              '   under several process names).')
m = m.replace('     SpringBoard: keyword lines only;\n',
              '     SpringBoard: keyword lines, and (v264, stability mode) a line with a word of stability at once, but not a\n'
              '                line with "error" alone; its last 40 lines are kept for its death.\n')
m = m.replace('\tfprintf(stderr, "noise: a line about nothing at all\\n");\n',
              '\tif (!strcmp(name, "SpringBoard")) {\n'
              '\t\tfprintf(stderr, "noise: a line about nothing at all\\n");\n'
              '\t\tfprintf(stderr, "SpringBoard: an error line of the noisy kind\\n");\n'
              '\t\tusleep(200000);\n'
              '\t\tfprintf(stderr, "SBRestartManager: the desktop is to be restarted (a test)\\n");\n'
              '\t\tfprintf(stderr, "WallpaperKit: Looking for default wallpaper based on deviceProductType \'iPhone17,1\'\\n");\n'
              '\t\tusleep(300000);\n'
              '\t\treturn 0;\n'
              '\t}\n'
              '\tfprintf(stderr, "noise: a line about nothing at all\\n");\n')
(here / 'hosttest/main264.c').write_text(m)

(here / 'hosttest/run264.sh').write_text('''#!/bin/bash
# Host test of the log capture library v264.  Prints, for the names SpringBoard, backboardd, Freeform, kbd,
# PosterBoard, MessagesBlastDoorService and Other, the lines the library passed on (here into a file, on the phone
# into the kernel's diagnostic channel) and the exit status of each run; then it names what the desktop's run must
# show (v264: stability mode).  run.sh (v244) and run247.sh stay for the libraries of those versions.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
# Every run under a watchdog (30 s): a crashed run must not hang the test.
limited() { local secs=$1; shift; "$@" & local p=$!; ( sleep "$secs"; kill $p 2>/dev/null ) & local w=$!; wait $p; local r=$?; kill $w 2>/dev/null; wait $w 2>/dev/null; return $r; }
trap 'rm -rf "$work"' EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror "$here/../logcap264.c" -o "$work/libpong-logcap.dylib" || exit 2
failed=0
for name in SpringBoard backboardd Freeform kbd PosterBoard MessagesBlastDoorService Other; do
  xcrun clang -Os -Wall -Wextra -Werror "$here/main264.c" -o "$work/$name" || exit 2
  out=$work/$name.txt
  status=0
  PONG_LOGCAP_TEST_FILE="$out" DYLD_INSERT_LIBRARIES="$work/libpong-logcap.dylib" limited 30 "$work/$name" 2>"$work/$name.stderr" || status=$?
  echo "== $name: exit status ${status:-0}; left on stderr: $(wc -c < "$work/$name.stderr" | tr -d ' ') bytes; $(grep -c '' "$out" 2>/dev/null || echo 0) lines passed on"
  sed 's/^/   /' "$out" 2>/dev/null || echo "   (nothing captured)"
  status=0
  if [ "$name" = SpringBoard ]; then
    check() { if [ "$2" = 0 ]; then echo "  ok   $1"; else echo "  FAIL $1"; failed=1; fi; }
    grep -q 'SBRestartManager: the desktop is to be restarted (a test)' "$out"; check "SpringBoard (stability mode of v264) passes a line with a word of stability on at once" $?
    grep -q 'WallpaperKit: Looking for default wallpaper' "$out"; check "SpringBoard passes its wallpaper line, as in v247" $?
    grep -q 'an error line of the noisy kind' "$out"; [ $? = 0 ] && bad=1 || bad=0; check "SpringBoard does not pass a line with 'error' alone (crash mode's indicators are not its)" $bad
    grep -q 'noise: a line about nothing at all' "$out"; [ $? = 0 ] && bad=1 || bad=0; check "SpringBoard does not pass a line of nothing, as in v247" $bad
  fi
done
exit $failed
''')
print('logcap264.c, build-logcap264.sh, hosttest/main264.c, hosttest/run264.sh written')
