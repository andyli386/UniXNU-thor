#!/usr/bin/env python3
"""kernel.py: the kernel edits of v262 in a working copy's XNU tree (the tree of thor-v261).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v262 changes in the kernel: the thread sampler is the library of v262 instead of v261's, under the same
processes, the same ready flag, the same stage call and the same diagnostic channel; the keyboard's width is a
library of its own (libpong-kbdwidth-v262), staged beside the others and put into SpringBoard and into every
application as the dictation guard is (a stage function, a stage call and a target rule), and its lines are taken by
the diagnostic channel under their prefix ("Pong Keyboard: ", printed as PONG KEYBOARD); and the witness prints one
line more.  Everything else is v261's.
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
EXIT = 'bsd/kern/kern_exit.c'
WITNESS = 'osfmk/kern/thor_witness_v235.h'

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V261_STAGE_PATH\nstatic unsigned thor_sample_v261_ready;\n',
    '\n#ifdef THOR_DICTATION_V255_STAGE_PATH\nstatic unsigned thor_dictation_v255_ready;\n',
    [('THOR_SAMPLE_V261', 'THOR_SAMPLE_V262', 3), ('thor_sample_v261', 'thor_sample_v262', 5),
     ('thor_stage_sample_v261', 'thor_stage_sample_v262', 1), ('THOR SAMPLE V261', 'THOR SAMPLE V262', 2)])

# the stage call among the others, with its guard (the guard of a block belongs to the edit)
once_edit(EXEC, '#ifdef THOR_SAMPLE_V261_STAGE_PATH\n\t\tthor_stage_sample_v261(p);\n#endif\n',
    '#ifdef THOR_SAMPLE_V262_STAGE_PATH\n\t\tthor_stage_sample_v262(p);\n#endif\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the target table of the sampler
rename_edit(EXEC,
    '#ifdef THOR_SAMPLE_V261_STAGE_PATH\n\t/* v253: the thread sampler.  THOR LOAD V252 named',
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n\t/* v255: the dictation guard',
    [('THOR_SAMPLE_V261', 'THOR_SAMPLE_V262', 2), ('thor_sample_v261', 'thor_sample_v262', 1),
     ('THOR SAMPLE V261', 'THOR SAMPLE V262', 2)])

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the keyboard's width
# the stage function, after the sampler's (before the dictation guard's)
once_edit(EXEC, '#endif\n#ifdef THOR_DICTATION_V255_STAGE_PATH\nstatic unsigned thor_dictation_v255_ready;\n',
    r'''#endif
#ifdef THOR_KBDWIDTH_V262_STAGE_PATH
static unsigned thor_kbdwidth_v262_ready;

/* v262 (Thor): the keyboard's width, put into SpringBoard and into every application by exec_inject_env below.
 * The system keyboard is laid out, drawn and touched in the process that shows it.  UIKit gives its container the
 * width of the device's class (414 points) where the panel is 480 wide (v260, v261): the keyboard was out of place
 * and its "123" page would not come in every application but the four the sampler fixes (v261).  The library wraps
 * +[UIKeyboardLayoutStar keyboardSizeForInputMode:screenTraits:keyboardType:] and returns the width of the screen
 * when UIKit made the keyboard narrower; it is quiet where UIKit is not there. */
static void
thor_stage_kbdwidth_v262(proc_t p)
{
	int error = thor_stage_data_payload(p, "/private/var/pong", THOR_KBDWIDTH_V262_STAGE_PATH,
	    thor_kbdwidth_v262_payload, sizeof(thor_kbdwidth_v262_payload), false);
	if (error) {
		printf("THOR KEYBOARD V262: stage failed error=%d\n", error);
		return;
	}
	__atomic_store_n(&thor_kbdwidth_v262_ready, 1, __ATOMIC_RELEASE);
	printf("THOR KEYBOARD V262: staged %s bytes=%zu\n", THOR_KBDWIDTH_V262_STAGE_PATH,
	    sizeof(thor_kbdwidth_v262_payload));
}
#endif
#ifdef THOR_DICTATION_V255_STAGE_PATH
static unsigned thor_dictation_v255_ready;
''')

# the stage call, after the dictation guard's
once_edit(EXEC, '#ifdef THOR_DICTATION_V255_STAGE_PATH\n\t\tthor_stage_dictation_v255(p);\n#endif\n',
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n\t\tthor_stage_dictation_v255(p);\n#endif\n'
    '#ifdef THOR_KBDWIDTH_V262_STAGE_PATH\n\t\tthor_stage_kbdwidth_v262(p);\n#endif\n')

# the target rule, before the UI adapter's: like the dictation guard's, with /System/Applications/ added
once_edit(EXEC, '#ifdef THOR_UI_RUNTIME_PAYLOAD\n\t/* v245: the signed UI adapter in PosterBoard.',
    r'''#ifdef THOR_KBDWIDTH_V262_STAGE_PATH
	/* v262: the keyboard's width (libpong-kbdwidth-v262), in SpringBoard and in every application, like the
	 * dictation guard above (the keyboard is laid out where the first responder is).  A process that keeps coming
	 * back is not given it after its twelfth start: the counts are kept in 1024 boxes by a hash of the name. */
	static const char keyboard_library[] = THOR_KBDWIDTH_V262_STAGE_PATH;
	static const struct { const char *name, *path; } keyboard_named[] = {
		{ "SpringBoard", "/System/Library/CoreServices/SpringBoard.app/SpringBoard" },
	};
	static const char *const keyboard_places[] = { "/Applications/", "/System/Applications/", "/private/var/containers/Bundle/Application/" };
	static unsigned keyboard_starts[1024];
	if (__atomic_load_n(&thor_kbdwidth_v262_ready, __ATOMIC_ACQUIRE) && imgp->ip_vp) {
		const size_t keyboard_size = used + (any ? 1 : 0) + sizeof(keyboard_library);
		char keyboard_path[192];
		int keyboard_path_length = sizeof(keyboard_path);
		if (keyboard_size <= size && imgp->ip_argspace >= keyboard_size + 2 * sizeof(uint64_t) &&
		    imgp->ip_strspace >= keyboard_size + 2 * sizeof(uint64_t) &&
		    vn_getpath(imgp->ip_vp, keyboard_path, &keyboard_path_length) == 0) {
			bool keyboard_here = false;
			for (unsigned i = 0; i < sizeof(keyboard_places) / sizeof(keyboard_places[0]); ++i) {
				keyboard_here = keyboard_here ||
				    !strncmp(keyboard_path, keyboard_places[i], strlen(keyboard_places[i]));
			}
			for (unsigned i = 0; i < sizeof(keyboard_named) / sizeof(keyboard_named[0]); ++i) {
				const size_t length = strlen(keyboard_named[i].name);
				keyboard_here = keyboard_here || (imgp->ip_ndp->ni_cnd.cn_namelen == length &&
				    !memcmp(name, keyboard_named[i].name, length) && !strcmp(keyboard_path, keyboard_named[i].path));
			}
			unsigned box = 2166136261U;
			for (size_t i = 0; i < imgp->ip_ndp->ni_cnd.cn_namelen; ++i) {
				box = (box ^ (unsigned char) name[i]) * 16777619U;
			}
			if (keyboard_here && __atomic_add_fetch(&keyboard_starts[box & 1023], 1U, __ATOMIC_RELAXED) <= 12) {
				if (any) env[used++] = ':';
				memcpy(env + used, keyboard_library, sizeof(keyboard_library));
				used += sizeof(keyboard_library) - 1;
				printf("THOR KEYBOARD V262: %s armed\n", name);
				any = true;
			} else if (keyboard_here && __atomic_load_n(&keyboard_starts[box & 1023], __ATOMIC_RELAXED) == 13) {
				printf("THOR KEYBOARD V262: not armed any more: %s is back for a thirteenth start\n", name);
			}
		}
	}
#endif
#ifdef THOR_UI_RUNTIME_PAYLOAD
	/* v245: the signed UI adapter in PosterBoard.''')

# ---------------------------------------------------------------- bsd/kern/kern_exit.c: the lines of the keyboard's width
once_edit(EXIT, '\tstatic const char dictation_prefix[] = "Pong Dictation: ";\n',
    '\tstatic const char dictation_prefix[] = "Pong Dictation: ";\n'
    '\t/* v262: the keyboard\'s width (libpong-kbdwidth-v262) is put into every application as the guard is: its lines\n'
    '\t * are known by their prefix too (at most 4 in a process; a budget of 2000). */\n'
    '\tstatic unsigned pong_keyboard_receipt_count;\n'
    '\tstatic const char keyboard_prefix[] = "Pong Keyboard: ";\n')
once_edit(EXIT, '\tconst bool dictation = !strncmp(text, dictation_prefix, sizeof(dictation_prefix) - 1);\n'
    '\tif (!settings && !renderer && !probe && !sampler && !dictation) return EPERM;\n',
    '\tconst bool dictation = !strncmp(text, dictation_prefix, sizeof(dictation_prefix) - 1);\n'
    '\tconst bool keyboard = !strncmp(text, keyboard_prefix, sizeof(keyboard_prefix) - 1);\n'
    '\tif (!settings && !renderer && !probe && !sampler && !dictation && !keyboard) return EPERM;\n')
once_edit(EXIT, '\t\t\tprintf("PONG DICTATION %s[%d]: %s\\n", process->p_comm, proc_getpid(process), text);\n'
    '\t\t}\n\t\treturn 0;\n\t}\n',
    '\t\t\tprintf("PONG DICTATION %s[%d]: %s\\n", process->p_comm, proc_getpid(process), text);\n'
    '\t\t}\n\t\treturn 0;\n\t}\n'
    '\tif (keyboard) {\n'
    '\t\tif (pong_metal_receipt_reserve(&pong_keyboard_receipt_count, 2000)) {\n'
    '\t\t\tsize_t end = strnlen(text, req->newlen);\n'
    '\t\t\tfor (size_t i = 0; i < end; i++) {\n'
    '\t\t\t\tuint8_t value = (uint8_t)text[i];\n'
    '\t\t\t\tif (value < 0x20 || value > 0x7e) {\n'
    '\t\t\t\t\ttext[i] = \'?\';\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n'
    '\t\t\ttext[end] = 0;\n'
    '\t\t\tprintf("PONG KEYBOARD %s[%d]: %s\\n", process->p_comm, proc_getpid(process), text);\n'
    '\t\t}\n'
    '\t\treturn 0;\n'
    '\t}\n')

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v262
V261_TAIL = ('for a panel 480 wide); carried: everything of v260 to v239, the v236 GPU hook, the v235 witness\\n");\n')
once_edit(WITNESS, V261_TAIL, V261_TAIL +
    '\tprintf("THOR WITNESS V262: the keyboard\'s width is raised to the screen\'s in every application (in v261 it was done in '
    'four), the cost of a change of thread is measured once in every process (a thread that only runs in user mode stopped '
    'twenty times; another woken while eight threads of the lowest priority run), and the next input mode the globe takes is '
    'written out; carried: everything of v261 to v239, the v236 GPU hook, the v235 witness\\n");\n')

# what the two "rename" spans must hold afterwards (the count of each in the span): checked by check()
RENAMED = [[('THOR_SAMPLE_V262', 3), ('thor_sample_v262', 5), ('thor_stage_sample_v262', 1), ('THOR SAMPLE V262', 2)],
           [('THOR_SAMPLE_V262', 2), ('thor_sample_v262', 1), ('THOR SAMPLE V262', 2)]]
OLD_NAMES = ['THOR_SAMPLE_V261', 'thor_sample_v261', 'THOR SAMPLE V261', 'libpong-sample-v261', 'thor_stage_sample_v261']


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
        start = start.replace('THOR_SAMPLE_V261', 'THOR_SAMPLE_V262').replace('thor_sample_v261', 'thor_sample_v262')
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
