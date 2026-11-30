#!/usr/bin/env python3
"""kernel.py: the kernel edits of v258 in a working copy's XNU tree (the tree of thor-v257).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v258 changes in the kernel: the thread sampler is the library of v258 instead of v257's, under the same
processes, the same ready flag, the same stage call and the same diagnostic channel; and the witness prints one line
more.  The library of v258 never stops its own thread (the sampling of the render server and of SpringBoard had ended
in their first minute since v254), says the frames of an abort, and reads the keyboard where it is drawn (InputUI).
The switch of the GPU driver's parallel cache walk is /chosen thor-gpu-cache-parallel (the driver reads it).  The
fault of WebKit that is not raised (v256), the dictation guard, the channel of bsd/kern/kern_exit.c and everything
else are v257's.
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
OLD, NEW = 'V257', 'V258'

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V257_STAGE_PATH\nstatic unsigned thor_sample_v257_ready;\n',
    '\n#ifdef THOR_DICTATION_V255_STAGE_PATH\nstatic unsigned thor_dictation_v255_ready;\n',
    [('THOR_SAMPLE_V257', 'THOR_SAMPLE_V258', 3), ('thor_sample_v257', 'thor_sample_v258', 5),
     ('thor_stage_sample_v257', 'thor_stage_sample_v258', 1), ('THOR SAMPLE V257', 'THOR SAMPLE V258', 2)])

# the stage call among the others, with its guard (the guard of a block belongs to the edit)
once_edit(EXEC, '#ifdef THOR_SAMPLE_V257_STAGE_PATH\n\t\tthor_stage_sample_v257(p);\n#endif\n',
    '#ifdef THOR_SAMPLE_V258_STAGE_PATH\n\t\tthor_stage_sample_v258(p);\n#endif\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the target table of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V257_STAGE_PATH\n\t/* v253: the thread sampler.  THOR LOAD V252 named',
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n\t/* v255: the dictation guard',
    [('THOR_SAMPLE_V257', 'THOR_SAMPLE_V258', 2), ('thor_sample_v257', 'thor_sample_v258', 1),
     ('THOR SAMPLE V257', 'THOR SAMPLE V258', 2)])

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v258
once_edit(WITNESS,
    'is gone (every process in which it began died: Notes and Settings since v254); in Reminders and Freeform the views of the keyboard are read after UIKit\'s own work; carried: everything of v256 to v239, the v236 GPU hook, the v235 witness\\n");\n',
    'is gone (every process in which it began died: Notes and Settings since v254); in Reminders and Freeform the views of the keyboard are read after UIKit\'s own work; carried: everything of v256 to v239, the v236 GPU hook, the v235 witness\\n");\n'
    '\tprintf("THOR WITNESS V258: the sampler never stops its own thread (the sampling of the render server and of SpringBoard had ended in their first minute since v254), says the frames of an abort, and reads the keyboard in InputUI, where it is drawn; /chosen thor-gpu-cache-parallel asks for the parallel walk of the GPU\'s cache maintenance; carried: everything of v257 to v239, the v236 GPU hook, the v235 witness\\n");\n')

# what the two "rename" spans must hold afterwards (the count of each in the span): checked by check()
RENAMED = [[('THOR_SAMPLE_V258', 3), ('thor_sample_v258', 5), ('thor_stage_sample_v258', 1), ('THOR SAMPLE V258', 2)],
           [('THOR_SAMPLE_V258', 2), ('thor_sample_v258', 1), ('THOR SAMPLE V258', 2)]]
OLD_NAMES = ['THOR_SAMPLE_V257', 'thor_sample_v257', 'THOR SAMPLE V257', 'libpong-sample-v257', 'thor_stage_sample_v257']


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
        start = start.replace('THOR_SAMPLE_V257', 'THOR_SAMPLE_V258').replace('thor_sample_v257', 'thor_sample_v258')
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
