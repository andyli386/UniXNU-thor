#!/usr/bin/env python3
"""kernel269.py <xnu-work> apply|check: the kernel edits of v269 on the tree of thor-v268.
  bsd/kern/kern_exec.c: the log capture goes into AegirPoster and KaleidoscopePoster too (they died at every start on
      v268 and had no capture);
  osfmk/kern/thor_witness_v235.h: one line more."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]


def edit(relative, old, new):
    path = root / relative
    text = path.read_text()
    if mode == 'apply':
        if text.count(new) == 1 and (old in new or old not in text):
            pass                                   # already made
        else:
            assert text.count(old) == 1 and text.count(new) == 0, (relative, text.count(old), text.count(new))
            text = text.replace(old, new)
            path.write_text(text)
    text = path.read_text()
    return text.count(new) == 1 and (old in new or old not in text)


WITNESS = 'osfmk/kern/thor_witness_v235.h'
TAIL268 = ('carried: everything of v267 to v239, the v236 GPU hook, the v235 witness\\n");\n')
LINE269 = ('\tprintf("THOR WITNESS V269: the switcher of the globe is wrapped where the globe is decided (the keyboard\'s own '
           "process: a keyboard that is enabled and selectable and missing from the switcher's list is added to it), the two poster "
           'extensions that died at every start have a Metal device and their log captured (AegirPoster and KaleidoscopePoster, '
           'in the Metal client list by the OS patch of this version), and the idle seconds of the desktop are looked at from the '
           'second one on; carried: everything of v268 to v239, the v236 GPU hook, the v235 witness\\n");\n')


def witness():
    path = root / WITNESS
    text = path.read_text()
    if mode == 'apply':
        if text.count(LINE269) != 1:
            assert text.count(TAIL268) == 1, (text.count(TAIL268),)
            text = text.replace(TAIL268, TAIL268 + LINE269)
            path.write_text(text)
    text = path.read_text()
    return text.count(LINE269) == 1 and text.count(TAIL268) == 1 and text.index(TAIL268) < text.index(LINE269)


ok = True
ok &= edit('bsd/kern/kern_exec.c',
           '''		{ "WeatherPoster", NULL },
		{ "MercuryPosterExtension", NULL },
		{ "LegacyPoster", NULL },
''',
           '''		{ "WeatherPoster", NULL },
		{ "MercuryPosterExtension", NULL },
		{ "LegacyPoster", NULL },
		/* v269: two poster extensions that died at every start of v268 without one line of reason (AegirPoster by
		 * an abort six times while the system came up; KaleidoscopePoster by a memory fault), matched by name alone. */
		{ "AegirPoster", NULL },
		{ "KaleidoscopePoster", NULL },
''')
ok &= witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
