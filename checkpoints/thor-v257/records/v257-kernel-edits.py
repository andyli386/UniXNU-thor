#!/usr/bin/env python3
"""kernel.py: the kernel edits of v257 in a working copy's XNU tree (the tree of thor-v256).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v257 changes in the kernel: the thread sampler is the library of v257 instead of v254's, under the same
processes and one more (Reminders), the same ready flag, the same stage call and the same diagnostic channel.  The
library of v254 asked UIKit, on the main thread, for the application, its windows and the screen; Notes and Settings
died by a signal 6 every time they were given the sampler in the logs of v254, v255 and v256 (22 times), and in v256
one to ten milliseconds after the line that said the look begins.  The look is gone; in Reminders and Freeform the
views of the keyboard are read after UIKit's own work.  The fault of WebKit that is not raised (v256), the dictation
guard, the channel of bsd/kern/kern_exit.c and everything else are v256's.  And the witness prints one line more.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]


def once(text, anchor, name):
    count = text.count(anchor)
    assert count == 1, f'{name}: anchor found {count} times: {anchor[:70]!r}'


# (file, kind, old, new): kind 'once' replaces a unique anchor; kind 'rename' replaces a span from a unique start
# marker up to (not including) a unique end marker with its own text in which every pair is replaced as often as
# `count` says (and the comment pairs are replaced once each).
edits = []


def once_edit(file, old, new):
    edits.append((file, 'once', old, new))


def rename_edit(file, start, end, pairs, comments):
    edits.append((file, 'rename', start, end, (pairs, comments)))


EXEC = 'bsd/kern/kern_exec.c'
EXIT = 'bsd/kern/kern_exit.c'
WITNESS = 'osfmk/kern/thor_witness_v235.h'

COMMENT_OLD_1 = ('\t * the place of the keyboard\'s window and views.  In the render server, SpringBoard, the keyboard, Settings, Notes,\n'
                 '\t * Freeform, InputUI and the shortcut runner (which ran 1.0 to 1.5 s a second for 68 s after the keyboard first\n'
                 '\t * appeared on v252); a process that keeps coming back is not given it after its twelfth start. */\n')
COMMENT_NEW_1 = ('\t * the place of the keyboard\'s window and views.  v257: the look at the keyboard is gone (every process in which\n'
                 '\t * it began died within ten milliseconds), and in Reminders and Freeform the views of the keyboard are read after\n'
                 '\t * UIKit\'s own work.  In the render server, SpringBoard, the keyboard, Settings, Notes, Freeform, InputUI, the\n'
                 '\t * shortcut runner (which ran 1.0 to 1.5 s a second for 68 s after the keyboard first appeared on v252) and\n'
                 '\t * Reminders; a process that keeps coming back is not given it after its twelfth start. */\n')
COMMENT_OLD_2 = '\t\t{ "BackgroundShortcutRunner", NULL },\n\t};\n'
COMMENT_NEW_2 = '\t\t{ "BackgroundShortcutRunner", NULL },\n\t\t{ "Reminders", NULL },             /* v257: where the keyboard\'s views are read */\n\t};\n'

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V254_STAGE_PATH\nstatic unsigned thor_sample_v254_ready;\n',
    '\n#ifdef THOR_DICTATION_V255_STAGE_PATH\nstatic unsigned thor_dictation_v255_ready;\n',
    [('THOR_SAMPLE_V254', 'THOR_SAMPLE_V257', 3), ('thor_sample_v254', 'thor_sample_v257', 5),
     ('thor_stage_sample_v254', 'thor_stage_sample_v257', 1), ('THOR SAMPLE V254', 'THOR SAMPLE V257', 2)],
    [])

# the stage call among the others, with its guard (the guard of a block belongs to the edit)
once_edit(EXEC, '#ifdef THOR_SAMPLE_V254_STAGE_PATH\n\t\tthor_stage_sample_v254(p);\n#endif\n',
    '#ifdef THOR_SAMPLE_V257_STAGE_PATH\n\t\tthor_stage_sample_v257(p);\n#endif\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the target table of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V254_STAGE_PATH\n\t/* v253: the thread sampler.  THOR LOAD V252 named',
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n\t/* v255: the dictation guard',
    [('THOR_SAMPLE_V254', 'THOR_SAMPLE_V257', 2), ('thor_sample_v254', 'thor_sample_v257', 1),
     ('THOR SAMPLE V254', 'THOR SAMPLE V257', 2)],
    [(COMMENT_OLD_1, COMMENT_NEW_1), (COMMENT_OLD_2, COMMENT_NEW_2)])

# ---------------------------------------------------------------- bsd/kern/kern_exit.c: the processes whose lines the sampler's channel takes
once_edit(EXIT, '\t    strcmp(process->p_comm, "BackgroundShortc") == 0;\n\t/* v255: the dictation guard (libpong-dictation-v255)',
    '\t    strcmp(process->p_comm, "BackgroundShortc") == 0 ||\n\t    strcmp(process->p_comm, "Reminders") == 0;\n\t/* v255: the dictation guard (libpong-dictation-v255)')

# ---------------------------------------------------------------- bsd/kern/kern_exit.c: the comment of the fault of v256
# A user fault is not fatal (it goes to the crash reporter for a backtrace only and the call returns): v256 took the
# fault of WebKit for what killed Settings and Notes, and that was wrong.  The code stays (it spares one report); the
# comment says what is known.
once_edit(EXIT,
    '\t/* v256 (Thor): the fault of WebKit that is not raised.  +[WebView initialize] of WebKitLegacy asks\n'
    '\t * os_variant_has_internal_dont_use("com.apple.WebKit") and, when the answer is yes and the process is an\n'
    '\t * application, calls os_fault_with_payload(31, 0, "WebView initialized") and goes on with its ordinary\n'
    '\t * initialisation only if the call returns.  This port is taken for an internal install, so every application\n'
    '\t * that makes a legacy WebView died at that call (the log of v254 and v255: Settings at its fourth second, on\n'
    '\t * its About pane, in -[PSWebContainerView init]; a report of CrashReporter with EXC_GUARD, GUARD_TYPE_USER,\n'
    '\t * namespace WEBKIT).  The one fault with that text returns: WebKit continues as it would on an ordinary\n'
    '\t * install.  Every other fault is raised as it was. */\n',
    '\t/* v256 (Thor): the fault with which WebKit bans the legacy WebView is not raised.  +[WebView initialize] of\n'
    '\t * WebKitLegacy asks os_variant_has_internal_dont_use("com.apple.WebKit") and, when the answer is yes and the\n'
    '\t * process is an application, calls os_fault_with_payload(31, 0, "WebView initialized") before its ordinary\n'
    '\t * initialisation.  This port is taken for an internal install.  A user fault is not fatal (it goes to the\n'
    '\t * crash reporter for a backtrace only and the call returns): v256 took this one for what killed Settings and\n'
    '\t * Notes in v254 and v255, which was wrong (the thread sampler\'s look at the keyboard did, see v257), so all\n'
    '\t * this does without is to spare the report.  Every other fault goes to the crash reporter as it was. */\n')

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v257
once_edit(WITNESS,
    'is not raised (THOR OS FAULT V256 lines say when it comes); carried: everything of v255 to v239, the v236 GPU hook, the v235 witness\\n");\n',
    'is not raised (THOR OS FAULT V256 lines say when it comes); carried: everything of v255 to v239, the v236 GPU hook, the v235 witness\\n");\n'
    '\tprintf("THOR WITNESS V257: the look of the thread sampler at the keyboard is gone (every process in which it began died: '
    'Notes and Settings since v254); in Reminders and Freeform the views of the keyboard are read after UIKit\'s own work; carried: '
    'everything of v256 to v239, the v236 GPU hook, the v235 witness\\n");\n')

# what the two "rename" spans must hold afterwards (the count of each in the span): checked by check()
RENAMED = [[('THOR_SAMPLE_V257', 3), ('thor_sample_v257', 5), ('thor_stage_sample_v257', 1), ('THOR SAMPLE V257', 2)],
           [('THOR_SAMPLE_V257', 2), ('thor_sample_v257', 1), ('THOR SAMPLE V257', 2), (COMMENT_NEW_1, 1), (COMMENT_NEW_2, 1)]]
OLD_NAMES = ['THOR_SAMPLE_V254', 'thor_sample_v254', 'THOR SAMPLE V254', 'libpong-sample-v254', 'thor_stage_sample_v254']


def renamed(text, pairs, comments):
    for old, new, count in pairs:
        assert text.count(old) == count, (old, text.count(old), count)
        text = text.replace(old, new)
    for old, new in comments:
        assert text.count(old) == 1, 'the comment is not there once: ' + old[:60]
        text = text.replace(old, new)
    return text


def spans():
    out = []
    for edit in edits:
        if edit[1] != 'rename':
            continue
        start, end = edit[2], edit[3]
        start = start.replace('THOR_SAMPLE_V254', 'THOR_SAMPLE_V257').replace('thor_sample_v254', 'thor_sample_v257')
        out.append((edit[0], start, end, RENAMED[len(out)]))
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
            once(text, old, file)
            text = text.replace(old, new)
        else:
            start, end = edit[2], edit[3]
            once(text, start, file + ' (span start)')
            once(text, end, file + ' (span end)')
            a, b = text.index(start), text.index(end)
            assert a < b, file
            text = text[:a] + renamed(text[a:b], *edit[4]) + text[b:]
        pending[file] = text
    for file, text in pending.items():
        for name in OLD_NAMES:
            assert name not in text, f'{name} is still in {file}'
        (root / file).write_text(text)
        print('edited', file)


def check():
    ok = True
    for edit in edits:
        text = (root / edit[0]).read_text()
        if edit[1] == 'once':
            if text.count(edit[3]) != 1:
                print('MISSING in', edit[0], ':', edit[3][:90].rstrip())
                ok = False
    for file, start, end, needles in spans():
        text = (root / file).read_text()
        if text.count(start) != 1 or text.count(end) != 1:
            print('MISSING in', file, ': the renamed block (', start[:60], ')')
            ok = False
            continue
        a, b = text.index(start), text.index(end)
        assert a < b
        for needle, count in needles:
            if text[a:b].count(needle) != count:
                print('WRONG in', file, ':', needle[:60], text[a:b].count(needle), 'times, not', count)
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
    sys.exit(0 if check() else 1)
