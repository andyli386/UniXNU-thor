#!/usr/bin/env python3
"""kernel271.py <xnu-work> apply|check: the kernel edits of v271 on the tree of thor-v270.
  bsd/kern/kern_exec.c and bsd/kern/kern_exit.c: the log capture goes into runningboardd and its lines are taken
      there (v271: the daemon that suspends applications; Settings was killed by the exit watchdog while it was
      suspended, and nothing said whether a resume was asked for);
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
TAIL270 = 'carried: everything of v269 to v239, the v236 GPU hook, the v235 witness\\n");\n'
LINE271 = ('\tprintf("THOR WITNESS V271: PosterBoard and every poster extension of the system have a Metal device (until v270 PosterBoard '
           'aborted each time the picker of the wallpapers asked it for the picture of the home screen: its device was nil), an '
           "uncaught exception tells the error under it (Notes ended at every start by a sentence of reason), and the lines of "
           "runningboardd that suspend, resume and terminate applications are in the log; carried: everything of v270 to v239, "
           'the v236 GPU hook, the v235 witness\\n");\n')


def witness():
    path = root / WITNESS
    text = path.read_text()
    if mode == 'apply':
        if text.count(LINE271) != 1:
            assert text.count(TAIL270) == 1, (text.count(TAIL270),)
            text = text.replace(TAIL270, TAIL270 + LINE271)
            path.write_text(text)
    text = path.read_text()
    return text.count(LINE271) == 1 and text.count(TAIL270) == 1 and text.index(TAIL270) < text.index(LINE271)


ok = True
ok &= edit('bsd/kern/kern_exec.c',
           '''		{ "AegirPoster", NULL },
		{ "KaleidoscopePoster", NULL },
''',
           '''		{ "AegirPoster", NULL },
		{ "KaleidoscopePoster", NULL },
		/* v271: the daemon that suspends applications (pid_suspend) and resumes them.  On v268 and before, Settings was
		 * killed by the exit watchdog while it was suspended by this daemon; the library passes on the lines that tell
		 * of suspending, resuming and terminating.  Matched by name alone. */
		{ "runningboardd", NULL },
''')
ok &= edit('bsd/kern/kern_exit.c',
           '''	    strcmp(process->p_comm, "LegacyPoster") == 0 ||
	    strcmp(process->p_comm, "MessagesBlastDo") == 0;
''',
           '''	    strcmp(process->p_comm, "LegacyPoster") == 0 ||
	    strcmp(process->p_comm, "MessagesBlastDo") == 0 ||
	    /* v271: the log capture in runningboardd (a process name is cut to 16 characters: runningboardd keeps all
	     * of its thirteen). */
	    strcmp(process->p_comm, "runningboardd") == 0;
''')
ok &= witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
