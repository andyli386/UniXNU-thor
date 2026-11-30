#!/usr/bin/env python3
"""kernel.py: the kernel edits of v254 in a working copy's XNU tree (the tree of thor-v253).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v254 changes in the kernel: the thread sampler is the library of v254 (every frame by its place in its image,
the notification storms, the place of the keyboard) instead of v253's, under the same processes, the same ready
flag, the same stage call and the same diagnostic channel; and the witness prints one line more.  The display
library of v253, the channel of bsd/kern/kern_exit.c and everything else are v253's.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]


def once(text, anchor, name):
    count = text.count(anchor)
    assert count == 1, f'{name}: anchor found {count} times: {anchor[:70]!r}'


# (file, kind, old, new): kind 'once' replaces a unique anchor; kind 'span' replaces from a unique start marker up to
# (not including) a unique end marker.  kind 'rename' is a span whose new text is the old text with the sampler's
# names and its comment changed.
edits = []


def once_edit(file, old, new):
    edits.append((file, 'once', old, new))


def span_edit(file, start, end, new):
    edits.append((file, 'span', start, end, new))


def rename_edit(file, start, end, pairs, comment):
    """the span from start to end with every pair replaced as often as `count` says, and `comment` in the place of
    the v253 comment (the first line of the block after its guard)"""
    edits.append((file, 'rename', start, end, (pairs, comment)))


EXEC = 'bsd/kern/kern_exec.c'
SAMPLE_OLD_COMMENT = ('\t/* v253: the thread sampler.  THOR LOAD V252 named the processes whose processor time grew while frames come (with\n'
                      '\t * nothing touched the render server still makes 27 to 33 frames a second at 1.2 to 1.7 processor-seconds a second;\n'
                      '\t * with the keyboard up Notes burns 1.0 to 1.5 s a second for ten frames), but no line said in which threads or in\n'
                      '\t * what code.  The library reads every thread\'s time once a second and, in a second with 200 ms or more, reports\n'
                      '\t * the stacks of the four busiest under PONG SAMPLE lines (bsd/kern/kern_exit.c takes them under a budget of their\n'
                      '\t * own).  In the render server, SpringBoard, the keyboard, Settings, Notes, Freeform, InputUI and the shortcut\n'
                      '\t * runner (which ran 1.0 to 1.5 s a second for 68 s after the keyboard first appeared on v252); a process that\n'
                      '\t * keeps coming back is not given it after its twelfth start. */\n')
SAMPLE_NEW_COMMENT = ('\t/* v253: the thread sampler.  THOR LOAD V252 named the processes whose processor time grew while frames come (with\n'
                      '\t * nothing touched the render server still makes 27 to 33 frames a second at 1.2 to 1.7 processor-seconds a second;\n'
                      '\t * with the keyboard up Notes burns 1.0 to 1.5 s a second for ten frames), but no line said in which threads or in\n'
                      '\t * what code.  The library reads every thread\'s time once a second and, in a second with 200 ms or more, reports\n'
                      '\t * the stacks of the four busiest under PONG SAMPLE lines (bsd/kern/kern_exit.c takes them under a budget of their\n'
                      '\t * own).  v254: every frame by its place in its image (the lines of v253 named most of them only as\n'
                      '\t * "<redacted>+0x38", which no disassembly can place), the names posted to NSNotificationCenter in a storm, and\n'
                      '\t * the place of the keyboard\'s window and views.  In the render server, SpringBoard, the keyboard, Settings, Notes,\n'
                      '\t * Freeform, InputUI and the shortcut runner (which ran 1.0 to 1.5 s a second for 68 s after the keyboard first\n'
                      '\t * appeared on v252); a process that keeps coming back is not given it after its twelfth start. */\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V253_STAGE_PATH\nstatic unsigned thor_sample_v253_ready;\n',
    '\n#ifdef THOR_WIFID_V244_STAGE_PATH\nstatic void\nthor_stage_wifid_v241(proc_t p)\n',
    [('THOR_SAMPLE_V253', 'THOR_SAMPLE_V254', 3), ('thor_sample_v253', 'thor_sample_v254', 5),
     ('thor_stage_sample_v253', 'thor_stage_sample_v254', 1), ('THOR SAMPLE V253', 'THOR SAMPLE V254', 2)],
    None)

# the stage call among the others, with its guard (the guard of a block belongs to the edit: one was left behind in v253)
once_edit(EXEC, '#ifdef THOR_SAMPLE_V253_STAGE_PATH\n\t\tthor_stage_sample_v253(p);\n#endif\n',
    '#ifdef THOR_SAMPLE_V254_STAGE_PATH\n\t\tthor_stage_sample_v254(p);\n#endif\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the target table of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V253_STAGE_PATH\n\t/* v253: the thread sampler.  THOR LOAD V252 named',
    '#ifdef THOR_UI_RUNTIME_PAYLOAD\n\t/* v245: the signed UI adapter in PosterBoard.',
    [('THOR_SAMPLE_V253', 'THOR_SAMPLE_V254', 2), ('thor_sample_v253', 'thor_sample_v254', 1),
     ('THOR SAMPLE V253', 'THOR SAMPLE V254', 2)],
    (SAMPLE_OLD_COMMENT, SAMPLE_NEW_COMMENT))

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v254
once_edit('osfmk/kern/thor_witness_v235.h',
    'spends its time (PONG SAMPLE lines); carried: everything of v252 to v239, the v236 GPU hook, the v235 witness\\n");\n',
    'spends its time (PONG SAMPLE lines); carried: everything of v252 to v239, the v236 GPU hook, the v235 witness\\n");\n'
    '\tprintf("THOR WITNESS V254: every frame of the thread sampler by its place in its image, the notification storms and the '
    'place of the keyboard are reported (PONG SAMPLE lines); carried: everything of v253 to v239, the v236 GPU hook, the v235 '
    'witness\\n");\n')

# what the two "rename" spans must hold afterwards (the count of each in the span): checked by check()
RENAMED = [('THOR_SAMPLE_V254', 3), ('thor_sample_v254', 5), ('thor_stage_sample_v254', 1), ('THOR SAMPLE V254', 2)], \
          [('THOR_SAMPLE_V254', 2), ('thor_sample_v254', 1), ('THOR SAMPLE V254', 2), (SAMPLE_NEW_COMMENT, 1)]
OLD_NAMES = ['THOR_SAMPLE_V253', 'thor_sample_v253', 'thor_stage_sample_v253', 'THOR SAMPLE V253', 'libpong-sample-v253']


def renamed(text, pairs, comment):
    for old, new, count in pairs:
        assert text.count(old) == count, (old, text.count(old), count)
        text = text.replace(old, new)
    if comment:
        assert text.count(comment[0]) == 1, 'the comment of v253 is not there once'
        text = text.replace(comment[0], comment[1])
    return text


def apply():
    pending = {}
    for number, edit in enumerate(edits):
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
            new = edit[4] if edit[1] == 'span' else renamed(text[a:b], *edit[4])
            text = text[:a] + new + text[b:]
        pending[file] = text
    for file, text in pending.items():
        for name in OLD_NAMES:
            assert name not in text, f'{name} is still in {file}'
        (root / file).write_text(text)
        print('edited', file)


def check():
    ok = True
    for number, edit in enumerate(edits):
        text = (root / edit[0]).read_text()
        if edit[1] == 'once':
            if text.count(edit[3]) != 1:
                print('MISSING in', edit[0], ':', edit[3][:90].rstrip())
                ok = False
        else:
            start, end = edit[2], edit[3]
            start = start.replace('THOR_SAMPLE_V253', 'THOR_SAMPLE_V254').replace('thor_sample_v253', 'thor_sample_v254')
            if text.count(start) != 1 or text.count(end) != 1:
                print('MISSING in', edit[0], ': the renamed block (', start[:60], ')')
                ok = False
                continue
            a, b = text.index(start), text.index(end)
            for needle, count in (RENAMED[0] if edit[4][1] is None else RENAMED[1]):
                if text[a:b].count(needle) != count:
                    print('WRONG in', edit[0], ':', needle[:60], text[a:b].count(needle), 'times, not', count)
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
