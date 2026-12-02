#!/usr/bin/env python3
"""kernel275.py <xnu-work> apply|check: the kernel edits of v277 on the tree of thor-v276 (those of v275 are applied first: they are found in place).

  (1) bsd/kern/kern_exec.c: the sysctl kern.thor_touch_idle_ms -- how long nobody has touched the panel (since the last
      touch, or since the boot when there has been none).  The sampler's thread in the live wallpaper's process reads it
      once a second and lets the wallpaper rest at 2 frames a second after 15 s (v273's second session: 27 minutes on the
      lock screen at 10 frames a second, touched in one second of them, a third of a second of processor time a second).
  (2) iokit/Kernel/MiniIOMobileFramebuffer.cpp: the brightness service says its first sixteen sends (not three), and a
      resend asked for by the panel's light is said with its result -- on v274's first session the level 891 was sent
      just BEFORE the panel was lit with its first frame (1612.81 s against 1612.83 s) and the screen came up dark until
      the brightness slider was moved; the next log tells whether the sends after the light fail.
  (3) osfmk/kern/thor_witness_v235.h: one line more."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]
ok = True


def T(text):
    out = []
    for line in text.split('\n'):
        bare = line.lstrip(' ')
        n = len(line) - len(bare)
        out.append('\t' * (n // 4) + ' ' * (n % 4) + bare)
    return '\n'.join(out)


def edit(relative, old, new):
    global ok
    old, new = T(old), T(new)
    path = root / relative
    text = path.read_text()
    if mode == 'apply':
        if text.count(new) == 1 and (old in new or old not in text):
            pass
        else:
            assert text.count(old) == 1 and text.count(new) == 0, (relative, text.count(old), text.count(new), old[:60])
            text = text.replace(old, new)
            path.write_text(text)
    text = path.read_text()
    good = text.count(new) == 1 and (old in new or old not in text)
    if not good:
        print('not in place:', relative, old[:60])
    return good


EXEC = 'bsd/kern/kern_exec.c'
FB = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
WITNESS = 'osfmk/kern/thor_witness_v235.h'

# (1) the idle of the touch
ok &= edit(EXEC,
           '''#include "thor_load.h"
''',
           '''#include "thor_load.h"
#include <sys/pong_input.h>     /* v275: the time of the last touch (pong_touch_last_event_time) */

/* v275: how long nobody has touched the panel.  The thread sampler's thread in the live wallpaper's process reads it once
 * a second (thor/libraries/sample263): after a quarter of a minute without a touch the wallpaper is held at two frames a
 * second.  On v273's second session the phone lay on its lock screen for 27 minutes with the wallpaper at ten frames a
 * second, was touched in one second of them, and the system used a third of a second of processor time a second. */
static int
sysctl_thor_touch_idle_ms SYSCTL_HANDLER_ARGS
{
#pragma unused(arg1, arg2)
    uint64_t now = 0, since = 0;
    absolutetime_to_nanoseconds(mach_absolute_time(), &now);
    const uint64_t last = pong_touch_last_event_time();     /* mach absolute time of the last touch, 0 before any */
    if (last && last <= mach_absolute_time()) {
        absolutetime_to_nanoseconds(last, &since);
    }
    const uint64_t idle = now > since ? (now - since) / 1000000ull : 0;
    const uint32_t value = idle > UINT32_MAX ? UINT32_MAX : (uint32_t)idle;
    return SYSCTL_OUT(req, &value, sizeof value);
}
SYSCTL_PROC(_kern, OID_AUTO, thor_touch_idle_ms, CTLTYPE_INT | CTLFLAG_RD | CTLFLAG_LOCKED, 0, 0, sysctl_thor_touch_idle_ms, "I",
    "milliseconds since the last touch on the panel, or since the boot when there has been none");
''')

# (2) the brightness service: sixteen sends are said; the resend after the light is said with its result
ok &= edit(FB,
           '''			if (fLines < kThorBacklightLines && (fSentCount <= 3 || !sent || fSentCount % kThorBacklightReportEvery == 0)) {''',
           '''			if (fLines < kThorBacklightLines && (fSentCount <= 16 || !sent || fSentCount % kThorBacklightReportEvery == 0)) {''')
ok &= edit(FB,
           '''		fWake = false;
		const bool resend = fResend;
		fResend = false;''',
           '''		fWake = false;
		const bool resend = fResend;
		fResend = false;
		if (resend && fLines < kThorBacklightLines) {   /* v275: the resend of the light is said, and what came of it */
			fLines++;
			IOLog("THOR BACKLIGHT V275: the panel is lit again: the level %u is asked for again (held so far: %u)\\n", fWanted, fHeld ? fLevel : 0);
		}''')

ok &= edit(FB,
           '''	if (fAsks < 3) {''',
           '''	if (fAsks < 16) {''')

ok &= edit(FB,
           '''		fRequested = true;''',
           '''		fRequested = true;
		fInARow = 0;                    /* v277: a new ask is a new chance (three failures in a row had stopped the panel for the boot) */''')
ok &= edit(FB,
           '''		if (fInARow >= 3) pending = false;   /* three in a row failed on the controller */''',
           '''		if (fInARow >= 3) pending = false;   /* three in a row failed on the controller */
		if (!pending && resend && fLines < kThorBacklightLines) {   /* v277: the resend of the light that is not sent says why */
			fLines++;
			IOLog("THOR BACKLIGHT V277: the resend of the light was not sent (asked %u, level %u, held %u, in a row %u)\\n",
			    fRequested ? 1 : 0, level, fHeld ? fLevel : 0, fInARow);
		}''')

TAIL276 = ('carried: everything of v275 to v239, the v236 GPU hook, the v235 witness\\n");\n')
LINE277 = ('\tprintf("THOR WITNESS V277: a new brightness ask clears the three failures in a row, a resend of the light that is not sent says why '
           '(on v276\'s first session a wake at the 1555th second lit the panel with the resend silently unsent and the screen stayed at the minimum '
           'level until the slider), and the switcher\'s getter of the list is wrapped only where a class implements it itself (v276\'s single original '
           'reached UIInputSwitcher\'s assertion, \'Subclass must implement\', and ended Settings and Notes); carried: everything of v276 to v239, the v236 GPU hook, the v235 witness\\n");\n')


def witness():
    path = root / WITNESS
    text = path.read_text()
    if mode == 'apply':
        if text.count(LINE277) != 1:
            assert text.count(TAIL276) == 1, (text.count(TAIL276),)
            text = text.replace(TAIL276, TAIL276 + LINE277)
            path.write_text(text)
    text = path.read_text()
    return text.count(LINE277) == 1 and text.count(TAIL276) == 1 and text.index(TAIL276) < text.index(LINE277)


ok &= witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
