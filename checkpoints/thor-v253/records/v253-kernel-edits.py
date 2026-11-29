#!/usr/bin/env python3
"""kernel.py: the kernel edits of v253 in a working copy's XNU tree (the tree of thor-v252).

usage: kernel.py <xnu-work> apply|check
apply: every anchor must be found exactly once before anything is written; check: every edit is present.
"""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]


def once(text, anchor, name):
    count = text.count(anchor)
    assert count == 1, f'{name}: anchor found {count} times: {anchor[:70]!r}'


# (file, kind, old, new): kind 'once' replaces a unique anchor; kind 'span' replaces from a unique start marker up to
# (not including) a unique end marker.  Everything is applied on the original text; the anchors never overlap.
edits = []


def once_edit(file, old, new):
    edits.append((file, 'once', old, new))


def span_edit(file, start, end, new):
    edits.append((file, 'span', start, end, new))


# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the display library of v253
EXEC = 'bsd/kern/kern_exec.c'

once_edit(EXEC,
    '#ifdef THOR_DISPLAY_V246_STAGE_PATH\n'
    'static unsigned thor_display_v246_ready;\n'
    '\n'
    'static void\n'
    'thor_stage_display_v245(proc_t p)\n'
    '{\n'
    '\tint error = thor_stage_data_payload(p, "/private/var/pong", THOR_DISPLAY_V246_STAGE_PATH,\n'
    '\t\tthor_display_v246_payload, sizeof(thor_display_v246_payload), false);\n'
    '\tif (error) {\n'
    '\t\tprintf("THOR DISPLAY V246: stage failed error=%d\\n", error);\n'
    '\t\treturn;\n'
    '\t}\n'
    '\t__atomic_store_n(&thor_display_v246_ready, 1, __ATOMIC_RELEASE);\n'
    '\tprintf("THOR DISPLAY V246: staged %s bytes=%zu\\n", THOR_DISPLAY_V246_STAGE_PATH,\n'
    '\t\tsizeof(thor_display_v246_payload));\n'
    '}\n'
    '#endif\n',
    '#ifdef THOR_DISPLAY_V253_STAGE_PATH\n'
    'static unsigned thor_display_v253_ready;\n'
    '\n'
    '/* v253 (Thor): the canvas the display library is to free or to write.  The render server drew at 1206x2622 from v242\n'
    ' * to v252 because a preference file on the data partition (com.apple.iokit.IOMobileGraphicsFamily: canvas_width 1206,\n'
    ' * canvas_height 2622) names that canvas to IOMobileFramebuffer, which gives it to the render server as the size to\n'
    ' * draw at; the framebuffer driver enlarged every frame to the 1440x3200 panel.  /chosen thor-display-canvas is the\n'
    ' * height the render server is to draw at: 0, or no such property, is the panel\'s own size (the library removes the\n'
    ' * two keys through cfprefsd in backboardd, before the framebuffer is opened); any other number is written as the\n'
    ' * canvas with the width of the identity\'s shape (2622: the picture of v252).  The kernel stages the value as four\n'
    ' * bytes beside the library, where the library reads it. */\n'
    '#define THOR_DISPLAY_CANVAS_FILE "/private/var/pong/thor-display-canvas"\n'
    '\n'
    'static void\n'
    'thor_stage_display_v253(proc_t p)\n'
    '{\n'
    '\tint error = thor_stage_data_payload(p, "/private/var/pong", THOR_DISPLAY_V253_STAGE_PATH,\n'
    '\t    thor_display_v253_payload, sizeof(thor_display_v253_payload), false);\n'
    '\tif (error) {\n'
    '\t\tprintf("THOR DISPLAY V253: stage failed error=%d\\n", error);\n'
    '\t\treturn;\n'
    '\t}\n'
    '\tuint32_t canvas = 0;\n'
    '\tDTEntry chosen = NULL;\n'
    '\tconst void *value = NULL;\n'
    '\tunsigned int size = 0;\n'
    '\tbool found = SecureDTLookupEntry(0, "/chosen", &chosen) == kSuccess &&\n'
    '\t    SecureDTGetProperty(chosen, "thor-display-canvas", (const void **)&value, &size) == kSuccess &&\n'
    '\t    value != NULL && size == sizeof(canvas);\n'
    '\tif (found) {\n'
    '\t\tmemcpy(&canvas, value, sizeof(canvas));\n'
    '\t}\n'
    '\tconst unsigned char bytes[4] = {\n'
    '\t\t(unsigned char) canvas, (unsigned char) (canvas >> 8),\n'
    '\t\t(unsigned char) (canvas >> 16), (unsigned char) (canvas >> 24),\n'
    '\t};\n'
    '\tint canvas_error = thor_stage_data_payload(p, "/private/var/pong", THOR_DISPLAY_CANVAS_FILE, bytes,\n'
    '\t    sizeof(bytes), false);\n'
    '\t__atomic_store_n(&thor_display_v253_ready, 1, __ATOMIC_RELEASE);\n'
    '\tprintf("THOR DISPLAY V253: staged %s bytes=%zu; canvas=%u %s (%s)\\n", THOR_DISPLAY_V253_STAGE_PATH,\n'
    '\t    sizeof(thor_display_v253_payload), canvas,\n'
    '\t    found ? (canvas ? "the height /chosen thor-display-canvas names" :\n'
    '\t    "the panel\'s own size (/chosen thor-display-canvas = 0)") : "the panel\'s own size (no /chosen thor-display-canvas)",\n'
    '\t    canvas_error ? "the canvas file could NOT be staged" : "and the canvas file is staged");\n'
    '}\n'
    '#endif\n')

once_edit(EXEC,
    '#ifdef THOR_DISPLAY_V246_STAGE_PATH\n'
    '\t/* v245: the display library, in the render server only.  Since v242 the render server draws at\n'
    '\t * 1206x2622 (the pixel size of the iPhone 16 Pro, the identity of the device tree) and the\n'
    '\t * framebuffer driver enlarges every frame to the 1440x3200 panel with the nearest neighbour: the\n'
    '\t * jagged edge the user sees, and 1.5-2 ms a frame.  -[BKSystemFacade startWindowServer] takes the\n'
    '\t * size of +[CADisplay mainDisplay] as its initial main screen size; the library reports what the\n'
    '\t * display says of itself and answers the panel\'s size for that one.  Boot argument pong_ca_native=0\n'
    '\t * leaves it at watching. */\n',
    '#ifdef THOR_DISPLAY_V253_STAGE_PATH\n'
    '\t/* v245: the display library, in the render server only, where the framebuffer is opened.  v253: it frees the canvas\n'
    '\t * of IOMobileFramebuffer (a preference of the data partition named 1206x2622, the size the render server drew\n'
    '\t * at from v242 to v252) or sets it to what /chosen thor-display-canvas names, and reports the display the\n'
    '\t * window server is given.  v246\'s hook of -[CADisplay bounds] stays in it (the panel\'s size for the identity\'s).\n'
    '\t * Boot argument pong_ca_native=0 leaves that hook at watching. */\n')
once_edit(EXEC, '\tstatic const char display_library[] = THOR_DISPLAY_V246_STAGE_PATH;\n',
    '\tstatic const char display_library[] = THOR_DISPLAY_V253_STAGE_PATH;\n')
once_edit(EXEC, '\t\t\t!__atomic_load_n(&thor_display_v246_ready, __ATOMIC_ACQUIRE) || !imgp->ip_vp ||\n',
    '\t\t\t!__atomic_load_n(&thor_display_v253_ready, __ATOMIC_ACQUIRE) || !imgp->ip_vp ||\n')
once_edit(EXEC, '\t\t\tprintf("THOR DISPLAY V246: not armed: the render server is back for a fourth start\\n");\n',
    '\t\t\tprintf("THOR DISPLAY V253: not armed: the render server is back for a fourth start\\n");\n')
once_edit(EXEC, '\t\tprintf("THOR DISPLAY V246: %s display library armed\\n", display_targets[i].name);\n',
    '\t\tprintf("THOR DISPLAY V253: %s display library armed\\n", display_targets[i].name);\n')

# ---------------------------------------------------------------- bsd/kern/kern_exec.c: the thread sampler of v253
once_edit(EXEC,
    '#ifdef THOR_WIFID_V244_STAGE_PATH\n'
    'static void\n'
    'thor_stage_wifid_v241(proc_t p)\n',
    '#ifdef THOR_SAMPLE_V253_STAGE_PATH\n'
    'static unsigned thor_sample_v253_ready;\n'
    '\n'
    'static void\n'
    'thor_stage_sample_v253(proc_t p)\n'
    '{\n'
    '\tint error = thor_stage_data_payload(p, "/private/var/pong", THOR_SAMPLE_V253_STAGE_PATH,\n'
    '\t    thor_sample_v253_payload, sizeof(thor_sample_v253_payload), false);\n'
    '\tif (error) {\n'
    '\t\tprintf("THOR SAMPLE V253: stage failed error=%d\\n", error);\n'
    '\t\treturn;\n'
    '\t}\n'
    '\t__atomic_store_n(&thor_sample_v253_ready, 1, __ATOMIC_RELEASE);\n'
    '\tprintf("THOR SAMPLE V253: staged %s bytes=%zu\\n", THOR_SAMPLE_V253_STAGE_PATH,\n'
    '\t    sizeof(thor_sample_v253_payload));\n'
    '}\n'
    '#endif\n'
    '\n'
    '#ifdef THOR_WIFID_V244_STAGE_PATH\n'
    'static void\n'
    'thor_stage_wifid_v241(proc_t p)\n')

once_edit(EXEC,
    '#ifdef THOR_DISPLAY_V246_STAGE_PATH\n'
    '\t\tthor_stage_display_v245(p);\n'
    '#endif\n'
    '#ifdef THOR_WIFID_V244_STAGE_PATH\n'
    '\t\tthor_stage_wifid_v241(p);\n'
    '#endif\n',
    '#ifdef THOR_DISPLAY_V253_STAGE_PATH\n'
    '\t\tthor_stage_display_v253(p);\n'
    '#endif\n'
    '#ifdef THOR_SAMPLE_V253_STAGE_PATH\n'
    '\t\tthor_stage_sample_v253(p);\n'
    '#endif\n'
    '#ifdef THOR_WIFID_V244_STAGE_PATH\n'
    '\t\tthor_stage_wifid_v241(p);\n'
    '#endif\n')

once_edit(EXEC,
    '\n'
    '#ifdef THOR_UI_RUNTIME_PAYLOAD\n'
    '\t/* v245: the signed UI adapter in PosterBoard.',
    '\n'
    '#ifdef THOR_SAMPLE_V253_STAGE_PATH\n'
    '\t/* v253: the thread sampler.  THOR LOAD V252 named the processes whose processor time grew while frames come (with\n'
    '\t * nothing touched the render server still makes 27 to 33 frames a second at 1.2 to 1.7 processor-seconds a second;\n'
    '\t * with the keyboard up Notes burns 1.0 to 1.5 s a second for ten frames), but no line said in which threads or in\n'
    '\t * what code.  The library reads every thread\'s time once a second and, in a second with 200 ms or more, reports\n'
    '\t * the stacks of the four busiest under PONG SAMPLE lines (bsd/kern/kern_exit.c takes them under a budget of their\n'
    '\t * own).  In the render server, SpringBoard, the keyboard, Settings, Notes, Freeform, InputUI and the shortcut\n'
    '\t * runner (which ran 1.0 to 1.5 s a second for 68 s after the keyboard first appeared on v252); a process that\n'
    '\t * keeps coming back is not given it after its twelfth start. */\n'
    '\tstatic const struct { const char *name, *path; } sample_targets[] = {\n'
    '\t\t{ "backboardd", "/usr/libexec/backboardd" },\n'
    '\t\t{ "SpringBoard", "/System/Library/CoreServices/SpringBoard.app/SpringBoard" },\n'
    '\t\t{ "kbd", "/System/Library/TextInput/kbd" },\n'
    '\t\t{ "Preferences", "/Applications/Preferences.app/Preferences" },\n'
    '\t\t{ "MobileNotes", NULL },            /* by name: its place was not read from this system */\n'
    '\t\t{ "Freeform", NULL },\n'
    '\t\t{ "InputUI", "/Applications/InputUI.app/InputUI" },\n'
    '\t\t{ "BackgroundShortcutRunner", NULL },\n'
    '\t};\n'
    '\tstatic unsigned sample_starts[sizeof(sample_targets) / sizeof(sample_targets[0])];\n'
    '\tstatic const char sample_library[] = THOR_SAMPLE_V253_STAGE_PATH;\n'
    '\tfor (unsigned i = 0; i < sizeof(sample_targets) / sizeof(sample_targets[0]); ++i) {\n'
    '\t\tconst size_t length = strlen(sample_targets[i].name);\n'
    '\t\tif (imgp->ip_ndp->ni_cnd.cn_namelen != length ||\n'
    '\t\t    memcmp(name, sample_targets[i].name, length)) continue;\n'
    '\t\tconst size_t sample_size = used + (any ? 1 : 0) + sizeof(sample_library);\n'
    '\t\tchar path[192];\n'
    '\t\tint path_length = sizeof(path);\n'
    '\t\tif (sample_size > size || imgp->ip_argspace < sample_size + 2 * sizeof(uint64_t) ||\n'
    '\t\t    imgp->ip_strspace < sample_size + 2 * sizeof(uint64_t) ||\n'
    '\t\t    !__atomic_load_n(&thor_sample_v253_ready, __ATOMIC_ACQUIRE) || !imgp->ip_vp ||\n'
    '\t\t    (sample_targets[i].path && (vn_getpath(imgp->ip_vp, path, &path_length) != 0 ||\n'
    '\t\t    strcmp(path, sample_targets[i].path)))) break;\n'
    '\t\t/* Should the process keep coming back because of the library, its thirteenth start runs without it. */\n'
    '\t\tif (__atomic_add_fetch(&sample_starts[i], 1U, __ATOMIC_RELAXED) > 12) {\n'
    '\t\t\tif (__atomic_load_n(&sample_starts[i], __ATOMIC_RELAXED) == 13) {\n'
    '\t\t\t\tprintf("THOR SAMPLE V253: not armed any more: %s is back for a thirteenth start\\n",\n'
    '\t\t\t\t    sample_targets[i].name);\n'
    '\t\t\t}\n'
    '\t\t\tbreak;\n'
    '\t\t}\n'
    '\t\tif (any) env[used++] = \':\';\n'
    '\t\tmemcpy(env + used, sample_library, sizeof(sample_library));\n'
    '\t\tused += sizeof(sample_library) - 1;\n'
    '\t\tprintf("THOR SAMPLE V253: %s sampler armed\\n", sample_targets[i].name);\n'
    '\t\tany = true;\n'
    '\t\tbreak;\n'
    '\t}\n'
    '#endif\n'
    '#ifdef THOR_UI_RUNTIME_PAYLOAD\n'
    '\t/* v245: the signed UI adapter in PosterBoard.')

# ---------------------------------------------------------------- bsd/kern/kern_exit.c: the diagnostic channel
EXIT = 'bsd/kern/kern_exit.c'
once_edit(EXIT,
    '\t    strcmp(process->p_comm, "SpringBoard") == 0;\n'
    '\tif (!settings && !renderer && !probe) return EPERM;\n',
    '\t    strcmp(process->p_comm, "SpringBoard") == 0 ||\n'
    '\t    /* v253: the log capture library was put into these processes in v251 and v252 without their names here, so\n'
    '\t     * its lines were refused (InputUI, the wallpaper extensions); a process name is cut to 16 characters. */\n'
    '\t    strcmp(process->p_comm, "InputUI") == 0 ||\n'
    '\t    strcmp(process->p_comm, "WeatherPoster") == 0 ||\n'
    '\t    strcmp(process->p_comm, "MercuryPosterExte") == 0 ||\n'
    '\t    strcmp(process->p_comm, "LegacyPoster") == 0 ||\n'
    '\t    strcmp(process->p_comm, "MessagesBlastDo") == 0;\n'
    '\t/* v253: the thread sampler (libpong-sample-v253) in the processes the kernel puts it into; its lines have a\n'
    '\t * prefix and a budget of their own below. */\n'
    '\tbool sampler = strcmp(process->p_comm, "backboardd") == 0 ||\n'
    '\t    strcmp(process->p_comm, "SpringBoard") == 0 ||\n'
    '\t    strcmp(process->p_comm, "kbd") == 0 ||\n'
    '\t    strcmp(process->p_comm, "Preferences") == 0 ||\n'
    '\t    strcmp(process->p_comm, "MobileNotes") == 0 ||\n'
    '\t    strcmp(process->p_comm, "Freeform") == 0 ||\n'
    '\t    strcmp(process->p_comm, "InputUI") == 0 ||\n'
    '\t    strcmp(process->p_comm, "BackgroundShortc") == 0;\n'
    '\tif (!settings && !renderer && !probe && !sampler) return EPERM;\n')

once_edit(EXIT,
    '\tif (probe && !strncmp(text, probe_prefix, sizeof(probe_prefix) - 1)) {\n'
    '\t\tif (pong_metal_receipt_reserve(&pong_probe_receipt_count, 12000)) {\n',
    '\t/* v253: the thread sampler\'s lines.  The log capture used 5394 of the 12000 probe lines in the 500 s of one boot\n'
    '\t * on v252, so that budget is 40000 now; the sampler reports at most 2000 lines in each of eight processes. */\n'
    '\tstatic unsigned pong_sample_receipt_count;\n'
    '\tstatic const char sample_prefix[] = "Pong Sample: ";\n'
    '\tif (sampler && !strncmp(text, sample_prefix, sizeof(sample_prefix) - 1)) {\n'
    '\t\tif (pong_metal_receipt_reserve(&pong_sample_receipt_count, 40000)) {\n'
    '\t\t\tsize_t end = strnlen(text, req->newlen);\n'
    '\t\t\tfor (size_t i = 0; i < end; i++) {\n'
    '\t\t\t\tuint8_t value = (uint8_t)text[i];\n'
    '\t\t\t\tif (value < 0x20 || value > 0x7e) {\n'
    '\t\t\t\t\ttext[i] = \'?\';\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n'
    '\t\t\ttext[end] = 0;\n'
    '\t\t\tprintf("PONG SAMPLE %s[%d]: %s\\n", process->p_comm, proc_getpid(process), text);\n'
    '\t\t}\n'
    '\t\treturn 0;\n'
    '\t}\n'
    '\tif (probe && !strncmp(text, probe_prefix, sizeof(probe_prefix) - 1)) {\n'
    '\t\tif (pong_metal_receipt_reserve(&pong_probe_receipt_count, 40000)) {\n')

# ---------------------------------------------------------------- osfmk/kern/thor_witness_v235.h: the line of v253
once_edit('osfmk/kern/thor_witness_v235.h',
    'carried: everything of v251 to v239, the v236 GPU hook, the v235 witness\\n");\n',
    'carried: everything of v251 to v239, the v236 GPU hook, the v235 witness\\n");\n'
    '\tprintf("THOR WITNESS V253: the render server draws the panel\'s own size again: a preference file on the data partition '
    'named a 1206x2622 canvas to IOMobileFramebuffer, and the display library frees it in backboardd before the framebuffer '
    'is opened (/chosen thor-display-canvas = 2622 names that canvas again); the thread sampler reports where a busy process '
    'spends its time (PONG SAMPLE lines); carried: everything of v252 to v239, the v236 GPU hook, the v235 witness\\n");\n')

# ---------------------------------------------------------------- iokit/Kernel/MiniIOMobileFramebuffer.cpp: what v252 believed
FB = 'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
span_edit(FB,
    '\t * With only the attributes (publishModesPlain) 22H374 finds no mode it can use: backboardd logs "Display 1 current\n',
    '\t * Besides the attributes each element now carries its binary description (ElementData), the timing says that it is\n',
    '\t * With the attributes alone (publishModesPlain), and with all that a real driver publishes (v252, on the phone),\n'
    '\t * 22H374 still logs "Display 1 current mode (16383 x 16383), preferred mode (0 x 0)": no publication of this\n'
    '\t * driver has given it a mode.  The render server\'s 1206x2622 of v242 to v252 had another cause, found on\n'
    '\t * 2026-11-29: a preference file on the data partition (com.apple.iokit.IOMobileGraphicsFamily, canvas_width\n'
    '\t * 1206, canvas_height 2622) named that canvas to IOMobileFramebuffer, which keeps it as the size the render server\n'
    '\t * is given; the apps drew their scenes at that size too, and this driver enlarged each frame with the bilinear\n'
    '\t * filter (v251): one resampling, and about 17 ms of processor time a frame.  v253\'s display library\n'
    '\t * (bsd/kern/kern_exec.c) frees the canvas in backboardd before the framebuffer is opened, so that the render\n'
    '\t * server draws the panel\'s own size and this driver copies 1:1.\n'
    '\t')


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
            start, end, new = edit[2], edit[3], edit[4]
            once(text, start, file + ' (span start)')
            once(text, end, file + ' (span end)')
            a, b = text.index(start), text.index(end)
            assert a < b, file
            text = text[:a] + new + text[b:]
        pending[file] = text
    for file, text in pending.items():
        (root / file).write_text(text)
        print('edited', file)


def check():
    ok = True
    for edit in edits:
        text = (root / edit[0]).read_text()
        new = edit[3] if edit[1] == 'once' else edit[4] + edit[3]
        if text.count(new) != 1:
            print('MISSING in', edit[0], ':', new[:90].rstrip())
            ok = False
    print('check:', 'ok' if ok else 'FAILED')
    return ok


if __name__ == '__main__':
    if mode == 'apply':
        apply()
        sys.exit(0 if check() else 1)
    sys.exit(0 if check() else 1)
