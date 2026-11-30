#!/usr/bin/env python3
"""kernel.py: the kernel edits of v256 in a working copy's XNU tree (the tree of thor-v255).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.

What v256 changes in the kernel: one fault is not raised.  WebKit bans the legacy WebView on what it takes for an
internal install: +[WebView initialize] of WebKitLegacy asks os_variant_has_internal_dont_use("com.apple.WebKit") and,
when the answer is yes and the process is an application, calls os_fault_with_payload(31, 0, "WebView initialized")
before it goes on with its ordinary initialisation.  This port reports an internal install, so every application that
makes a legacy WebView died at that call (v254, v255: Settings on its About pane in -[PSWebContainerView init]).
The one fault with that text returns; every other fault is raised as it was.  The two injected libraries are rebuilt
under their names (their digests are in thor/libraries.json).  And the witness prints one line more.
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


EXIT = 'bsd/kern/kern_exit.c'
WITNESS = 'osfmk/kern/thor_witness_v235.h'

# ---------------------------------------------------------------- bsd/kern/kern_exit.c: the fault of WebKit that is not raised
once_edit(EXIT,
    '\t\t\tif (atomic_compare_exchange_strong_explicit(&p->p_user_faults,\n'
    '\t\t\t    &old_value, old_value + 1, memory_order_relaxed,\n'
    '\t\t\t    memory_order_relaxed)) {\n'
    '\t\t\t\tbreak;\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n'
    '\n'
    '\tKERNEL_DEBUG_CONSTANT(BSDDBG_CODE(DBG_BSD_PROC, BSD_PROC_EXITREASON_CREATE) | DBG_FUNC_NONE,\n',
    '\t\t\tif (atomic_compare_exchange_strong_explicit(&p->p_user_faults,\n'
    '\t\t\t    &old_value, old_value + 1, memory_order_relaxed,\n'
    '\t\t\t    memory_order_relaxed)) {\n'
    '\t\t\t\tbreak;\n'
    '\t\t\t}\n'
    '\t\t}\n'
    '\t}\n'
    '\n'
    '#if defined(PONG) && (DEVELOPMENT || DEBUG)\n'
    '\t/* v256 (Thor): the fault of WebKit that is not raised.  +[WebView initialize] of WebKitLegacy asks\n'
    '\t * os_variant_has_internal_dont_use("com.apple.WebKit") and, when the answer is yes and the process is an\n'
    '\t * application, calls os_fault_with_payload(31, 0, "WebView initialized") and goes on with its ordinary\n'
    '\t * initialisation only if the call returns.  This port is taken for an internal install, so every application\n'
    '\t * that makes a legacy WebView died at that call (the log of v254 and v255: Settings at its fourth second, on\n'
    '\t * its About pane, in -[PSWebContainerView init]; a report of CrashReporter with EXC_GUARD, GUARD_TYPE_USER,\n'
    '\t * namespace WEBKIT).  The one fault with that text returns: WebKit continues as it would on an ordinary\n'
    '\t * install.  Every other fault is raised as it was. */\n'
    '\tif ((internal_flags & OS_REASON_IFLAG_USER_FAULT) && reason_namespace == OS_REASON_WEBKIT &&\n'
    '\t    reason_code == 0 && reason_string != USER_ADDR_NULL) {\n'
    '\t\tchar fault_text[24];        /* the eighteen letters and the terminator */\n'
    '\t\tvm_size_t fault_copied = 0;\n'
    '\t\tif (copyinstr(reason_string, fault_text, sizeof(fault_text), &fault_copied) == 0 &&\n'
    '\t\t    fault_copied == sizeof("WebView initialized") &&\n'
    '\t\t    !memcmp(fault_text, "WebView initialized", sizeof("WebView initialized"))) {\n'
    '\t\t\tprintf("THOR OS FAULT V256: os_fault of WebKit \\"%s\\" by %s[%d] is not raised: the system is taken for an "\n'
    '\t\t\t    "internal install\\n", fault_text, p->p_comm, proc_getpid(p));\n'
    '\t\t\treturn 0;\n'
    '\t\t}\n'
    '\t}\n'
    '#endif\n'
    '\n'
    '\tKERNEL_DEBUG_CONSTANT(BSDDBG_CODE(DBG_BSD_PROC, BSD_PROC_EXITREASON_CREATE) | DBG_FUNC_NONE,\n')

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v256
once_edit(WITNESS,
    'UIKit that took the main thread); carried: everything of v254 to v239, the v236 GPU hook, the v235 witness\\n");\n',
    'UIKit that took the main thread); carried: everything of v254 to v239, the v236 GPU hook, the v235 witness\\n");\n'
    '\tprintf("THOR WITNESS V256: the fault of WebKit with which it bans the legacy WebView on what it takes for an internal '
    'install is not raised (THOR OS FAULT V256 lines say when it comes); carried: everything of v255 to v239, the v236 GPU '
    'hook, the v235 witness\\n");\n')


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
