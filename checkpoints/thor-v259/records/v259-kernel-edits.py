#!/usr/bin/env python3
"""kernel.py: the kernel edits of v259 in a working copy's XNU tree (the tree of thor-v258).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v259 changes in the kernel: the thread sampler is the library of v259 instead of v258's, under the same
processes, the same ready flag, the same stage call and the same diagnostic channel; and the witness prints one line
more.  The library of v259 looks eight times a second at the busiest threads of a busy process and tallies the places
it finds, reading each stopped thread's stack straight from memory (with a call into the kernel for every frame
record, a thread stayed stopped for a quarter of a second and more at some samples of v258: the sampler itself made
frames drop), and reads the keyboard in the applications that show it (the star of the system keyboard is laid out
and touched in the application's own process: the tracer of v258 sat in InputUI and never ran).  /chosen
thor-gpu-cache-parallel stays 1 (the driver of v258).  Everything else is v258's.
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
OLD, NEW = 'V258', 'V259'

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V258_STAGE_PATH\nstatic unsigned thor_sample_v258_ready;\n',
    '\n#ifdef THOR_DICTATION_V255_STAGE_PATH\nstatic unsigned thor_dictation_v255_ready;\n',
    [('THOR_SAMPLE_V258', 'THOR_SAMPLE_V259', 3), ('thor_sample_v258', 'thor_sample_v259', 5),
     ('thor_stage_sample_v258', 'thor_stage_sample_v259', 1), ('THOR SAMPLE V258', 'THOR SAMPLE V259', 2)])

# the stage call among the others, with its guard (the guard of a block belongs to the edit)
once_edit(EXEC, '#ifdef THOR_SAMPLE_V258_STAGE_PATH\n\t\tthor_stage_sample_v258(p);\n#endif\n',
    '#ifdef THOR_SAMPLE_V259_STAGE_PATH\n\t\tthor_stage_sample_v259(p);\n#endif\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the target table of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V258_STAGE_PATH\n\t/* v253: the thread sampler.  THOR LOAD V252 named',
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n\t/* v255: the dictation guard',
    [('THOR_SAMPLE_V258', 'THOR_SAMPLE_V259', 2), ('thor_sample_v258', 'thor_sample_v259', 1),
     ('THOR SAMPLE V258', 'THOR SAMPLE V259', 2)])

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v259
V258_TAIL = 'asks for the parallel walk of the GPU\'s cache maintenance; carried: everything of v257 to v239, the v236 GPU hook, the v235 witness\\n");\n'
once_edit(WITNESS, V258_TAIL, V258_TAIL +
    '\tprintf("THOR WITNESS V259: the busiest threads of a busy process get eight looks a second, tallied by place and read from their own stack without a call into the kernel (the sampler of v258 stopped threads for a quarter of a second and more: it made frames drop itself); the keyboard is read in the application that shows it, not in InputUI (its star is laid out and touched there: the tracer of v258 sat in InputUI and never ran); the reason of an exception keeps its letters as escapes; carried: everything of v258 to v239, the v236 GPU hook, the v235 witness\\n");\n')

# what the two "rename" spans must hold afterwards (the count of each in the span): checked by check()
RENAMED = [[('THOR_SAMPLE_V259', 3), ('thor_sample_v259', 5), ('thor_stage_sample_v259', 1), ('THOR SAMPLE V259', 2)],
           [('THOR_SAMPLE_V259', 2), ('thor_sample_v259', 1), ('THOR SAMPLE V259', 2)]]
OLD_NAMES = ['THOR_SAMPLE_V258', 'thor_sample_v258', 'THOR SAMPLE V258', 'libpong-sample-v258', 'thor_stage_sample_v258']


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
        start = start.replace('THOR_SAMPLE_V258', 'THOR_SAMPLE_V259').replace('thor_sample_v258', 'thor_sample_v259')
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
