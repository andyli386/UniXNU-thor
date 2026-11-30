#!/usr/bin/env python3
"""kernel.py: the kernel edits of v260 in a working copy's XNU tree (the tree of thor-v259).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v260 changes in the kernel: the thread sampler is the library of v260 instead of v259's, under the same
processes, the same ready flag, the same stage call and the same diagnostic channel; and the witness prints one line
more.  The library of v259 ended Notes, Settings and Reminders when the keyboard first appeared in them: its question
to MobileGestalt came before everything else and sent `count` to the canvas sizes, which are data.  The library of
v260 asks that question once, after the first line of the keyboard, through readers that ask every object first;
looks at the busiest threads sixteen times a second at chance instants; and tells a watch for one second only.
Everything else is v259's.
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
# `count` says.
edits = []


def once_edit(file, old, new):
    edits.append((file, 'once', old, new))


def rename_edit(file, start, end, pairs):
    edits.append((file, 'rename', start, end, pairs))


EXEC = 'bsd/kern/kern_exec.c'
WITNESS = 'osfmk/kern/thor_witness_v235.h'
OLD, NEW = 'V259', 'V260'

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V259_STAGE_PATH\nstatic unsigned thor_sample_v259_ready;\n',
    '\n#ifdef THOR_DICTATION_V255_STAGE_PATH\nstatic unsigned thor_dictation_v255_ready;\n',
    [('THOR_SAMPLE_V259', 'THOR_SAMPLE_V260', 3), ('thor_sample_v259', 'thor_sample_v260', 5),
     ('thor_stage_sample_v259', 'thor_stage_sample_v260', 1), ('THOR SAMPLE V259', 'THOR SAMPLE V260', 2)])

# the stage call among the others, with its guard (the guard of a block belongs to the edit)
once_edit(EXEC, '#ifdef THOR_SAMPLE_V259_STAGE_PATH\n\t\tthor_stage_sample_v259(p);\n#endif\n',
    '#ifdef THOR_SAMPLE_V260_STAGE_PATH\n\t\tthor_stage_sample_v260(p);\n#endif\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the target table of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V259_STAGE_PATH\n\t/* v253: the thread sampler.  THOR LOAD V252 named',
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n\t/* v255: the dictation guard',
    [('THOR_SAMPLE_V259', 'THOR_SAMPLE_V260', 2), ('thor_sample_v259', 'thor_sample_v260', 1),
     ('THOR SAMPLE V259', 'THOR SAMPLE V260', 2)])

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v260
V259_TAIL = 'the reason of an exception keeps its letters as escapes; carried: everything of v258 to v239, the v236 GPU hook, the v235 witness\\n");\n'
once_edit(WITNESS, V259_TAIL, V259_TAIL +
    '\tprintf("THOR WITNESS V260: the sampler never ends a process for the keyboard (that of v259 sent count to the canvas sizes of MobileGestalt, which are data, and ended Notes, Settings and Reminders nine times): the question to MobileGestalt is asked once, after the first line of the keyboard, and every read asks the object first; sixteen looks a second at chance instants; carried: everything of v259 to v239, the v236 GPU hook, the v235 witness\\n");\n')

# what the two "rename" spans must hold afterwards (the count of each in the span): checked by check()
RENAMED = [[('THOR_SAMPLE_V260', 3), ('thor_sample_v260', 5), ('thor_stage_sample_v260', 1), ('THOR SAMPLE V260', 2)],
           [('THOR_SAMPLE_V260', 2), ('thor_sample_v260', 1), ('THOR SAMPLE V260', 2)]]
OLD_NAMES = ['THOR_SAMPLE_V259', 'thor_sample_v259', 'THOR SAMPLE V259', 'libpong-sample-v259', 'thor_stage_sample_v259']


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
        start = start.replace('THOR_SAMPLE_V259', 'THOR_SAMPLE_V260').replace('thor_sample_v259', 'thor_sample_v260')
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
            text = text[:a] + renamed(text[a:b], edit[4]) + text[b:]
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
