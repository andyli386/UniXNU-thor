#!/usr/bin/env python3
"""kernel268.py <xnu-work> apply|check: the kernel edits of v268 on the tree of thor-v267.
  bsd/kern/kern_exec.c: the keyboard's library goes into backboardd too (its lists are made there, before the keyboard's
      own process starts and reads them);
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
TAIL267 = ('carried: everything of v266 to v239, the v236 GPU hook, the v235 witness\\n");\n')


def witness():
    path = root / WITNESS
    text = path.read_text()
    line = ('\tprintf("THOR WITNESS V268: the lists of keyboards are made in backboardd first (the keyboard\'s own process starts before '
            "SpringBoard and kept the lists it read at its start: on v267 the globe still took the emoji keyboard), the GPU driver's "
            "lanes run in every phase (on v267 none did: 0 phases), and the thread sampler looks at twelve idle seconds of the desktop "
            "processes (what asks for ten frames a second while nobody touches the phone); carried: everything of v267 to v239, the v236 "
            'GPU hook, the v235 witness\\n");\n')
    if mode == 'apply':
        assert text.count(TAIL267) == 1 and 'THOR WITNESS V268' not in text, (text.count(TAIL267),)
        text = text.replace(TAIL267, TAIL267 + line)
        path.write_text(text)
    text = path.read_text()
    return text.count(line) == 1 and text.count(TAIL267) == 1 and text.index(TAIL267) < text.index(line)


ok = True
ok &= edit('bsd/kern/kern_exec.c',
           '''	/* v267: the keyboard's width and its lists (libpong-kbdwidth-v267; v262 raised the width), in SpringBoard and in every
	 * application, like the
	 * dictation guard above''',
           '''	/* v267: the keyboard's width and its lists (libpong-kbdwidth-v267; v262 raised the width), in SpringBoard and in every
	 * application, like the
	 * dictation guard above.  v268: into backboardd as well, for the lists only (it has no class of the keyboard and its
	 * hook there is not made): backboardd starts at 31 s, before the keyboard's own process at 44 s, which reads the lists
	 * once and keeps them (on v267 the lists were made right in SpringBoard at 63 s and the globe still took the emoji
	 * keyboard)''')
ok &= edit('bsd/kern/kern_exec.c',
           '''	static const struct { const char *name, *path; } keyboard_named[] = {
		{ "SpringBoard", "/System/Library/CoreServices/SpringBoard.app/SpringBoard" },
	};''',
           '''	static const struct { const char *name, *path; } keyboard_named[] = {
		{ "SpringBoard", "/System/Library/CoreServices/SpringBoard.app/SpringBoard" },
		{ "backboardd", "/usr/libexec/backboardd" },
	};''')
ok &= witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
