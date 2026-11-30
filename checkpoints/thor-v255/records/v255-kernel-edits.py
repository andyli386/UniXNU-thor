#!/usr/bin/env python3
"""kernel.py: the kernel edits of v255 in a working copy's XNU tree (the tree of thor-v254).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v255 changes in the kernel: a second injected library, the dictation guard, is staged with the others and put
into SpringBoard and into every application (its lines reach the kernel's channel under a prefix of their own), and
the witness prints one line more.  The sampler of v254, the display library of v253 and everything else stay.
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


EXEC = 'bsd/kern/kern_exec.c'
EXIT = 'bsd/kern/kern_exit.c'
WITNESS = 'osfmk/kern/thor_witness_v235.h'

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the stage function of the guard
WIFID_STAGE = '\n#ifdef THOR_WIFID_V244_STAGE_PATH\nstatic void\nthor_stage_wifid_v241(proc_t p)\n'
once_edit(EXEC, WIFID_STAGE,
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n'
    'static unsigned thor_dictation_v255_ready;\n'
    '\n'
    '/* v255 (Thor): the dictation guard, put into SpringBoard and into every application by exec_inject_env below.\n'
    ' * With the keyboard up (v252, v253), and from the fourth second of any application started some time after the\n'
    ' * boot (v254: Notes, Settings and Photos, killed by the watchdog), the main thread ran a round hundreds of times a\n'
    ' * second: AssistantServices tells UIKit that the availability of dictation changed, UIKit asks whether the\n'
    ' * dictation language is enabled, the language is not in the cached dictionary, UIKit asks AssistantServices for\n'
    ' * the languages of the device, which has no saved language code and computes the answer anew with ICU, and the\n'
    ' * update makes AssistantServices tell UIKit again.  The guard keeps the answers of UIKit for its questions and\n'
    ' * lets one tell a second through, so the round ends. */\n'
    'static void\n'
    'thor_stage_dictation_v255(proc_t p)\n'
    '{\n'
    '\tint error = thor_stage_data_payload(p, "/private/var/pong", THOR_DICTATION_V255_STAGE_PATH,\n'
    '\t    thor_dictation_v255_payload, sizeof(thor_dictation_v255_payload), false);\n'
    '\tif (error) {\n'
    '\t\tprintf("THOR DICTATION V255: stage failed error=%d\\n", error);\n'
    '\t\treturn;\n'
    '\t}\n'
    '\t__atomic_store_n(&thor_dictation_v255_ready, 1, __ATOMIC_RELEASE);\n'
    '\tprintf("THOR DICTATION V255: staged %s bytes=%zu\\n", THOR_DICTATION_V255_STAGE_PATH,\n'
    '\t    sizeof(thor_dictation_v255_payload));\n'
    '}\n'
    '#endif\n'
    + WIFID_STAGE)

# the stage call among the others, with its guard
once_edit(EXEC,
    '#ifdef THOR_SAMPLE_V254_STAGE_PATH\n'
    '\t\tthor_stage_sample_v254(p);\n'
    '#endif\n',
    '#ifdef THOR_SAMPLE_V254_STAGE_PATH\n'
    '\t\tthor_stage_sample_v254(p);\n'
    '#endif\n'
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n'
    '\t\tthor_stage_dictation_v255(p);\n'
    '#endif\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the injection into every application
UI_RUNTIME = '#ifdef THOR_UI_RUNTIME_PAYLOAD\n\t/* v245: the signed UI adapter in PosterBoard.'
once_edit(EXEC, UI_RUNTIME,
    '#ifdef THOR_DICTATION_V255_STAGE_PATH\n'
    '\t/* v255: the dictation guard (libpong-dictation-v255), in SpringBoard and in every application: the executable\n'
    '\t * under /Applications or in an application\'s container (AssistantServices is not linked by UIKit: UIKit loads it\n'
    '\t * when dictation is first asked for, and from then on the round of the comment above takes the main thread\n'
    '\t * whenever a tell of a changed availability comes).  The guard is quiet where UIKit is not there.  A process\n'
    '\t * that keeps coming back is not given it after its twelfth start: the counts are kept in 1024 boxes by a hash\n'
    '\t * of the name (two names may share a box, which only ends the guard the earlier). */\n'
    '\tstatic const char dictation_library[] = THOR_DICTATION_V255_STAGE_PATH;\n'
    '\tstatic const struct { const char *name, *path; } dictation_named[] = {\n'
    '\t\t{ "SpringBoard", "/System/Library/CoreServices/SpringBoard.app/SpringBoard" },\n'
    '\t};\n'
    '\tstatic const char *const dictation_places[] = { "/Applications/", "/private/var/containers/Bundle/Application/" };\n'
    '\tstatic unsigned dictation_starts[1024];\n'
    '\tif (__atomic_load_n(&thor_dictation_v255_ready, __ATOMIC_ACQUIRE) && imgp->ip_vp) {\n'
    '\t\tconst size_t dictation_size = used + (any ? 1 : 0) + sizeof(dictation_library);\n'
    '\t\tchar dictation_path[192];\n'
    '\t\tint dictation_path_length = sizeof(dictation_path);\n'
    '\t\tif (dictation_size <= size && imgp->ip_argspace >= dictation_size + 2 * sizeof(uint64_t) &&\n'
    '\t\t    imgp->ip_strspace >= dictation_size + 2 * sizeof(uint64_t) &&\n'
    '\t\t    vn_getpath(imgp->ip_vp, dictation_path, &dictation_path_length) == 0) {\n'
    '\t\t\tbool dictation_here = false;\n'
    '\t\t\tfor (unsigned i = 0; i < sizeof(dictation_places) / sizeof(dictation_places[0]); ++i) {\n'
    '\t\t\t\tdictation_here = dictation_here ||\n'
    '\t\t\t\t    !strncmp(dictation_path, dictation_places[i], strlen(dictation_places[i]));\n'
    '\t\t\t}\n'
    '\t\t\tfor (unsigned i = 0; i < sizeof(dictation_named) / sizeof(dictation_named[0]); ++i) {\n'
    '\t\t\t\tconst size_t length = strlen(dictation_named[i].name);\n'
    '\t\t\t\tdictation_here = dictation_here || (imgp->ip_ndp->ni_cnd.cn_namelen == length &&\n'
    '\t\t\t\t    !memcmp(name, dictation_named[i].name, length) && !strcmp(dictation_path, dictation_named[i].path));\n'
    '\t\t\t}\n'
    '\t\t\tunsigned box = 2166136261U;\n'
    '\t\t\tfor (size_t i = 0; i < imgp->ip_ndp->ni_cnd.cn_namelen; ++i) {\n'
    '\t\t\t\tbox = (box ^ (unsigned char) name[i]) * 16777619U;\n'
    '\t\t\t}\n'
    '\t\t\tif (dictation_here && __atomic_add_fetch(&dictation_starts[box & 1023], 1U, __ATOMIC_RELAXED) <= 12) {\n'
    '\t\t\t\tif (any) env[used++] = \':\';\n'
    '\t\t\t\tmemcpy(env + used, dictation_library, sizeof(dictation_library));\n'
    '\t\t\t\tused += sizeof(dictation_library) - 1;\n'
    '\t\t\t\tprintf("THOR DICTATION V255: %s armed\\n", name);\n'
    '\t\t\t\tany = true;\n'
    '\t\t\t} else if (dictation_here && __atomic_load_n(&dictation_starts[box & 1023], __ATOMIC_RELAXED) == 13) {\n'
    '\t\t\t\tprintf("THOR DICTATION V255: not armed any more: %s is back for a thirteenth start\\n", name);\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n'
    '#endif\n'
    + UI_RUNTIME)

# ---------------------------------------------------------------- bsd/kern/kern_exit.c: the lines of the guard, from any process
once_edit(EXIT,
    '\tif (!settings && !renderer && !probe && !sampler) return EPERM;\n'
    '\tif (!req->newptr || !req->newlen || req->newlen >= sizeof(text)) return EINVAL;\n'
    '\tint error = SYSCTL_IN(req, text, req->newlen);\n'
    '\tif (error) return error;\n'
    '\ttext[req->newlen] = 0;\n',
    '\t/* v255: the dictation guard (libpong-dictation-v255) is put into every application, so its lines are known by\n'
    '\t * their prefix and not by the process: every process may offer a line now, and one without the prefix is\n'
    '\t * refused here unless the process is named above.  The guard reports at most 24 lines in a process. */\n'
    '\tstatic unsigned pong_dictation_receipt_count;\n'
    '\tstatic const char dictation_prefix[] = "Pong Dictation: ";\n'
    '\tif (!req->newptr || !req->newlen || req->newlen >= sizeof(text)) return EINVAL;\n'
    '\tint error = SYSCTL_IN(req, text, req->newlen);\n'
    '\tif (error) return error;\n'
    '\ttext[req->newlen] = 0;\n'
    '\tconst bool dictation = !strncmp(text, dictation_prefix, sizeof(dictation_prefix) - 1);\n'
    '\tif (!settings && !renderer && !probe && !sampler && !dictation) return EPERM;\n'
    '\tif (dictation) {\n'
    '\t\tif (pong_metal_receipt_reserve(&pong_dictation_receipt_count, 4000)) {\n'
    '\t\t\tsize_t end = strnlen(text, req->newlen);\n'
    '\t\t\tfor (size_t i = 0; i < end; i++) {\n'
    '\t\t\t\tuint8_t value = (uint8_t)text[i];\n'
    '\t\t\t\tif (value < 0x20 || value > 0x7e) {\n'
    '\t\t\t\t\ttext[i] = \'?\';\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n'
    '\t\t\ttext[end] = 0;\n'
    '\t\t\tprintf("PONG DICTATION %s[%d]: %s\\n", process->p_comm, proc_getpid(process), text);\n'
    '\t\t}\n'
    '\t\treturn 0;\n'
    '\t}\n')

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v255
once_edit(WITNESS,
    'place of the keyboard are reported (PONG SAMPLE lines); carried: everything of v253 to v239, the v236 GPU hook, the v235 witness\\n");\n',
    'place of the keyboard are reported (PONG SAMPLE lines); carried: everything of v253 to v239, the v236 GPU hook, the v235 witness\\n");\n'
    '\tprintf("THOR WITNESS V255: the dictation guard keeps the answers of UIKit about the dictation language and lets one tell '
    'of a changed availability a second through, in SpringBoard and in every application (the round of AssistantServices and '
    'UIKit that took the main thread); carried: everything of v254 to v239, the v236 GPU hook, the v235 witness\\n");\n')


def apply():
    pending = {}
    for edit in edits:
        file = edit[0]
        text = pending.get(file)
        if text is None:
            text = (root / file).read_text()
        old, new = edit[2], edit[3]
        once(text, old, file)
        text = text.replace(old, new)
        pending[file] = text
    for file, text in pending.items():
        (root / file).write_text(text)
        print('edited', file)


def check():
    ok = True
    for edit in edits:
        text = (root / edit[0]).read_text()
        if text.count(edit[3]) != 1:
            print('MISSING in', edit[0], ':', edit[3][:90].rstrip())
            ok = False
    print('check:', 'ok' if ok else 'FAILED')
    return ok


if __name__ == '__main__':
    if mode == 'apply':
        apply()
        sys.exit(0 if check() else 1)
    sys.exit(0 if check() else 1)
