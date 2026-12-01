#!/usr/bin/env python3
"""kernel267.py <xnu-work> apply|check: the kernel edits of v267 on the tree of thor-v266.
  bsd/kern/thor_load.h: the report while the panel is off comes every ten seconds (the deadline was made in
      milliseconds: it came every ten milliseconds and used its 240 lines in the first seconds);
  iokit/Kernel/MiniIOMobileFramebuffer.cpp: a fade of the brightness never goes below the panel's minimum, and the
      first level of the boot is not faded (nothing was sent to fade from: v266 sent 0 as the first step); its lines
      say V267;
  bsd/kern/kern_exec.c, bsd/kern/kern_exit.c: the keyboard library is v267's (its names and lines say V267);
  osfmk/kern/thor_witness_v235.h: one line more."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]


def edit(relative, changes):
    """Each change is (old, new, how many): before the edit the old text is there that many times and the new one not
    at all; after it the new one is there that many times and the old one is gone (unless it is part of the new)."""
    path = root / relative
    text = path.read_text()
    ok = True
    for old, new, count in changes:
        if mode == 'apply':
            assert text.count(old) == count and text.count(new) == 0, (relative, text.count(old), text.count(new), old[:70])
            text = text.replace(old, new)
        else:
            ok &= text.count(old) == 0 and text.count(new) >= count
    if mode == 'apply':
        path.write_text(text)
    return ok


FADE_OLD = '''		if (fadeNs && !resend) {
			uint64_t gone = 0;
			absolutetime_to_nanoseconds(now - fadeAt, &gone);
			if (gone < fadeNs) {
				level = static_cast<uint32_t>(static_cast<int64_t>(from) +
				    (static_cast<int64_t>(wanted) - static_cast<int64_t>(from)) * static_cast<int64_t>(gone) / static_cast<int64_t>(fadeNs));
				nextTick = now + thor_backlight_tick;
			}
		}
'''
FADE_NEW = '''		/* v267: only from a level the panel was given (nothing is sent to fade from before the first level: v266 faded
		 * the first level of the boot up from 0). */
		if (fadeNs && !resend && fHeld) {
			uint64_t gone = 0;
			absolutetime_to_nanoseconds(now - fadeAt, &gone);
			if (gone < fadeNs) {
				level = static_cast<uint32_t>(static_cast<int64_t>(from) +
				    (static_cast<int64_t>(wanted) - static_cast<int64_t>(from)) * static_cast<int64_t>(gone) / static_cast<int64_t>(fadeNs));
				nextTick = now + thor_backlight_tick;
			}
		}
		/* v267: a step of a fade goes to the panel as the level iOS asks for does: never below the panel's minimum
		 * (the first step of the first fade on v266 was 0, which the panel shows black for a moment). */
		level = thorBacklightPanelLevel(level);
'''
WITNESS = 'osfmk/kern/thor_witness_v235.h'
TAIL266 = ('carried: everything of v265 to v239, the v236 GPU hook, the v235 witness\\n\");\n')
LINE267 = ('\tprintf("THOR WITNESS V267: the lists of keyboards are made to name the Pinyin layout that is here (the stock list named '
           "the iPhone's ten-key Pinyin, so the globe had no other keyboard to go to), a fade of the brightness never goes below the "
           "panel's minimum, the report while the panel is off comes every ten seconds, the modem is asked to go online until it is "
           "(v264 to v266 asked once, and the modem refused), and the GPU driver walks the cache of a submit over four lanes "
           "(/chosen thor-gpu-cache-lanes = 4); carried: everything of v266 to v239, the v236 GPU hook, the v235 witness\\n\");\n")


def witness():
    path = root / WITNESS
    text = path.read_text()
    if mode == 'apply':
        assert text.count(TAIL266) == 1 and 'THOR WITNESS V267' not in text, (text.count(TAIL266),)
        text = text.replace(TAIL266, TAIL266 + LINE267)
        path.write_text(text)
    text = path.read_text()
    return text.count(LINE267) == 1 and text.count(TAIL266) == 1 and text.index(TAIL266) < text.index(LINE267)


ok = True
ok &= edit('bsd/kern/thor_load.h', [(
    '\tclock_interval_to_deadline(THOR_LOAD_OFF_SECONDS, NSEC_PER_MSEC, &deadline);',
    '\tclock_interval_to_deadline(THOR_LOAD_OFF_SECONDS, NSEC_PER_SEC, &deadline);   /* v267: seconds, not milliseconds */', 1)])
fb = (root / 'iokit/Kernel/MiniIOMobileFramebuffer.cpp').read_text()
ok &= edit('iokit/Kernel/MiniIOMobileFramebuffer.cpp', [(FADE_OLD, FADE_NEW, 1)] + [
    ('THOR BACKLIGHT V266: ', 'THOR BACKLIGHT V267: ', fb.count('THOR BACKLIGHT V266: '))])
kexec = (root / 'bsd/kern/kern_exec.c').read_text()
ok &= edit('bsd/kern/kern_exec.c', [
    ('kbdwidth_v262', 'kbdwidth_v267', kexec.count('kbdwidth_v262')),
    ('KBDWIDTH_V262', 'KBDWIDTH_V267', kexec.count('KBDWIDTH_V262')),
    ('THOR KEYBOARD V262: ', 'THOR KEYBOARD V267: ', kexec.count('THOR KEYBOARD V262: ')),
    ("\t/* v262: the keyboard's width (libpong-kbdwidth-v262), in SpringBoard and in every application, like the",
     "\t/* v267: the keyboard's width and its lists (libpong-kbdwidth-v267; v262 raised the width), in SpringBoard and in every\n\t * application, like the", 1),
])
ok &= edit('bsd/kern/kern_exit.c', [(
    "\t/* v262: the keyboard's width (libpong-kbdwidth-v262) is put into every application as the guard is: its lines",
    "\t/* v262 and v267: the keyboard's width and its lists (libpong-kbdwidth-v267) are put into every application as the guard is: its lines", 1)])
ok &= witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
