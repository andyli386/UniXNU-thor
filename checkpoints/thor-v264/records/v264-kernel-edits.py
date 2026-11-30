#!/usr/bin/env python3
"""kernel.py: the kernel edits of v264 in a working copy's XNU tree (the tree of thor-v263), besides
brightness264.py and load264.py, which change the framebuffer driver and thor_load.h.

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v264 changes here: the log capture library is the one of v264 instead of v247's, for the same processes and
under the same stage function (in bsd/kern/kern_exec.c: the stage function, the target table and the stage call);
and the witness prints one line more.  Everything else is v263's.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]

edits = []


def once_edit(file, old, new):
    edits.append((file, 'once', old, new))


def rename_edit(file, start, end, pairs):
    edits.append((file, 'rename', start, end, pairs))


EXEC = 'bsd/kern/kern_exec.c'
WITNESS = 'osfmk/kern/thor_witness_v235.h'

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the log capture library
rename_edit(EXEC,
    '#ifdef THOR_LOGCAP_V247_STAGE_PATH\nstatic unsigned thor_logcap_v247_ready;\n',
    '\n#ifdef THOR_DISPLAY_V253_STAGE_PATH\nstatic unsigned thor_display_v253_ready;\n',
    [('THOR_LOGCAP_V247', 'THOR_LOGCAP_V264', 3), ('thor_logcap_v247', 'thor_logcap_v264', 5),
     ('THOR LOGCAP V247', 'THOR LOGCAP V264', 2)])
once_edit(EXEC,
    '#ifdef THOR_LOGCAP_V264_STAGE_PATH\nstatic unsigned thor_logcap_v264_ready;\n',
    '#ifdef THOR_LOGCAP_V264_STAGE_PATH\nstatic unsigned thor_logcap_v264_ready;\n'
    '\n'
    '/* v264: the library is logcap264.c (the same file as v247\'s for every process but the desktop).  SpringBoard is in\n'
    ' * stability mode: it keeps its last 40 lines and tells them, with the signal, the registers and the frames, when it\n'
    ' * dies; lines with a word of stability are passed on at once (at most 80); its os_log is mirrored for 1800 s.  In the\n'
    ' * log of v261 the desktop was restarted at 250.5 s and nothing of the process was captured by then. */\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the target table of the log capture library
rename_edit(EXEC,
    '#ifdef THOR_LOGCAP_V247_STAGE_PATH\n\t/* v244: the log capture library.',
    '\n#ifdef THOR_DISPLAY_V253_STAGE_PATH\n\t/* v245: the display library',
    [('THOR_LOGCAP_V247', 'THOR_LOGCAP_V264', 2), ('thor_logcap_v247', 'thor_logcap_v264', 1),
     ('THOR LOGCAP V247', 'THOR LOGCAP V264', 1)])
once_edit(EXEC,
    "\t * the stack of a fatal signal; backboardd's first lines are all passed on; more indicator words. */\n",
    "\t * the stack of a fatal signal; backboardd's first lines are all passed on; more indicator words.\n"
    "\t * v264 (logcap264.c): SpringBoard is in stability mode as well: its last 40 lines are told when it dies,\n"
    "\t * lines with a word of stability are passed on at once (at most 80), and its os_log is mirrored for 1800 s. */\n")

# the stage call among the others, with its guard (the guard of a block belongs to the edit)
once_edit(EXEC, '#ifdef THOR_LOGCAP_V247_STAGE_PATH\n\t\tthor_stage_logcap_v244(p);\n#endif\n',
    '#ifdef THOR_LOGCAP_V264_STAGE_PATH\n\t\tthor_stage_logcap_v244(p);\n#endif\n')

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v264
V263_TAIL = ('has the UI adapter at each of its first sixty-four starts (four before); carried: everything of v262 to v239, '
             'the v236 GPU hook, the v235 witness\\n");\n')
once_edit(WITNESS, V263_TAIL, V263_TAIL +
    '\tprintf("THOR WITNESS V264: the modem is kept up after its watch and asked to go online (/chosen thor-modem-keep), the '
    'panel\'s brightness is a service of its own (/chosen thor-panel-brightness), the desktop keeps its last lines for its '
    'death (stability mode of the log capture) and the time is reported while the panel is off; carried: everything of v263 '
    'to v239, the v236 GPU hook, the v235 witness\\n");\n')

OLD_NAMES = ['LOGCAP_V247', 'logcap_v247', 'LOGCAP V247', 'logcap-v247']


def renamed(text, pairs):
    for old, new, count in pairs:
        assert text.count(old) == count, (old, text.count(old), count)
        text = text.replace(old, new)
    return text


def spans():
    out = []
    for edit in edits:
        if edit[1] != 'rename':
            continue
        start, end = edit[2], edit[3]
        start = start.replace('THOR_LOGCAP_V247', 'THOR_LOGCAP_V264').replace('thor_logcap_v247', 'thor_logcap_v264')
        out.append((edit[0], start, end, edit[4]))
    return out


def apply():
    pending = {}
    for edit in edits:
        file = edit[0]
        text = pending.get(file)
        if text is None:
            text = (root / file).read_text()
        if edit[1] == 'once':
            old, new = edit[2], edit[3]
            assert text.count(old) == 1, (file, text.count(old), old[:70])
            text = text.replace(old, new)
        else:
            start, end = edit[2], edit[3]
            assert text.count(start) == 1 and text.count(end) == 1, (file, text.count(start), text.count(end))
            a, b = text.index(start), text.index(end)
            assert a < b, file
            text = text[:a] + renamed(text[a:b], edit[4]) + text[b:]
        pending[file] = text
    for file, text in pending.items():
        for name in OLD_NAMES:
            assert name not in text, f'{name} is still in {file}'
        (root / file).write_text(text)
        print('edited', file)
    check()


def check():
    ok = True
    for edit in edits:
        text = (root / edit[0]).read_text()
        if edit[1] == 'once' and text.count(edit[3]) != 1:
            print('MISSING in', edit[0], ':', edit[3][:90].rstrip())
            ok = False
    for file, start, end, pairs in spans():
        text = (root / file).read_text()
        if text.count(start) != 1 or text.count(end) != 1:
            print('MISSING in', file, ': the renamed block (', start[:60], ')')
            ok = False
            continue
        a, b = text.index(start), text.index(end)
        assert a < b
        for old, new, count in pairs:
            if text[a:b].count(new) != count:
                print('WRONG in', file, ':', new[:60], text[a:b].count(new), 'times, not', count)
                ok = False
    for name in OLD_NAMES:
        if name in (root / EXEC).read_text():
            print('STILL THERE in', EXEC, ':', name)
            ok = False
    print('check:', 'ok' if ok else 'FAILED')
    return ok


if __name__ == '__main__':
    if mode == 'apply':
        apply()
    sys.exit(0 if check() else 1)
