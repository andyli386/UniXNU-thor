#!/usr/bin/env python3
"""kernel.py: the kernel edits of v263 in a working copy's XNU tree (the tree of thor-v262).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v263 changes in the kernel: the thread sampler is the library of v263 instead of v262's, under the same
processes, the same ready flag, the same stage call and the same diagnostic channel; PosterBoard gets the UI adapter
at each of its first sixty-four starts (four before: after three it ran without the adapter, and without it it cannot
open its data store and dies at once, so the wallpaper was lost for the rest of the boot); and the witness prints one
line more.  Everything else is v262's.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]


def once(text, anchor, name):
    count = text.count(anchor)
    assert count == 1, f'{name}: anchor found {count} times: {anchor[:70]!r}'


edits = []


def once_edit(file, old, new):
    edits.append((file, 'once', old, new))


def rename_edit(file, start, end, pairs):
    edits.append((file, 'rename', start, end, pairs))


EXEC = 'bsd/kern/kern_exec.c'
WITNESS = 'osfmk/kern/thor_witness_v235.h'

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V262_STAGE_PATH\nstatic unsigned thor_sample_v262_ready;\n',
    '\n#ifdef THOR_KBDWIDTH_V262_STAGE_PATH\nstatic unsigned thor_kbdwidth_v262_ready;\n',
    [('THOR_SAMPLE_V262', 'THOR_SAMPLE_V263', 3), ('thor_sample_v262', 'thor_sample_v263', 5),
     ('thor_stage_sample_v262', 'thor_stage_sample_v263', 1), ('THOR SAMPLE V262', 'THOR SAMPLE V263', 2)])

# the stage call among the others, with its guard (the guard of a block belongs to the edit)
once_edit(EXEC, '#ifdef THOR_SAMPLE_V262_STAGE_PATH\n\t\tthor_stage_sample_v262(p);\n#endif\n',
    '#ifdef THOR_SAMPLE_V263_STAGE_PATH\n\t\tthor_stage_sample_v263(p);\n#endif\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the target table of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V262_STAGE_PATH\n\t/* v253: the thread sampler.  THOR LOAD V252 named',
    '#ifdef THOR_KBDWIDTH_V262_STAGE_PATH\n\t/* v262: the keyboard\'s width',
    [('THOR_SAMPLE_V262', 'THOR_SAMPLE_V263', 2), ('thor_sample_v262', 'thor_sample_v263', 1),
     ('THOR SAMPLE V262', 'THOR SAMPLE V263', 2)])

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: PosterBoard's UI adapter
once_edit(EXEC,
    '\t\t\t/* Should PosterBoard keep coming back because of the adapter, its fourth start runs without it. */\n'
    '\t\t\tstatic unsigned poster_starts;\n'
    '\t\t\tif (__atomic_add_fetch(&poster_starts, 1U, __ATOMIC_RELAXED) <= 3) {\n',
    '\t\t\t/* v263: PosterBoard has the adapter at each of its first sixty-four starts (four before).  Without it the\n'
    '\t\t\t * process cannot open its data store on this volume and dies at once (v261: every start after the third\n'
    '\t\t\t * ended with exit 133, and the wallpaper was lost for the rest of the boot). */\n'
    '\t\t\tstatic unsigned poster_starts;\n'
    '\t\t\tif (__atomic_add_fetch(&poster_starts, 1U, __ATOMIC_RELAXED) <= 64) {\n')
once_edit(EXEC,
    '\t\t\t\tprintf("THOR UI runtime V245: PosterBoard adapter not armed: PosterBoard is back for a fourth start\\n");\n',
    '\t\t\t\tprintf("THOR UI runtime V245: PosterBoard adapter not armed: PosterBoard is back for a sixty-fifth start\\n");\n')

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v263
V262_TAIL = 'is written out; carried: everything of v261 to v239, the v236 GPU hook, the v235 witness\\n");\n'
once_edit(WITNESS, V262_TAIL, V262_TAIL +
    '\tprintf("THOR WITNESS V263: the thread sampler no longer ends a process (a thread that ends between the listing of '
    'the threads and the watch is not watched: in v261 the sampler ended SpringBoard twice at every boot), and PosterBoard '
    'has the UI adapter at each of its first sixty-four starts (four before); carried: everything of v262 to v239, the '
    'v236 GPU hook, the v235 witness\\n");\n')

# what the two "rename" spans must hold afterwards (the count of each in the span): checked by check()
RENAMED = [[('THOR_SAMPLE_V263', 3), ('thor_sample_v263', 5), ('thor_stage_sample_v263', 1), ('THOR SAMPLE V263', 2)],
           [('THOR_SAMPLE_V263', 2), ('thor_sample_v263', 1), ('THOR SAMPLE V263', 2)]]
OLD_NAMES = ['THOR_SAMPLE_V262', 'thor_sample_v262', 'THOR SAMPLE V262', 'libpong-sample-v262', 'thor_stage_sample_v262']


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
        start = start.replace('THOR_SAMPLE_V262', 'THOR_SAMPLE_V263').replace('thor_sample_v262', 'thor_sample_v263')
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
