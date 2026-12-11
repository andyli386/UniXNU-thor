from pathlib import Path
def edit(name, pairs):
    f=Path(name)
    text=f.read_text()
    for before, after in pairs:
        assert text.count(before)==1,(name,before)
        text=text.replace(before,after)
    f.write_text(text)
edit('build-settings-trace.sh',[('window_cpu223.m -o','window_cpu223.m tap_pc225.c -o')])
edit('window_cpu223.h',[('unsigned in_window;','unsigned in_window, pc_token;')])
edit('window_cpu223.m',[
 ('#include "window_cpu223.h"','#include "window_cpu223.h"\n#include "tap_pc225.h"'),
 ('    pending.start=0;\n    if(accepted', '    pending.start=0;\n    (void)settings_pc225_end();\n    if(accepted'),
 ('                pending.end_cpu=UINT64_MAX;','                pending.end_cpu=UINT64_MAX;\n                settings_pc225_arm(stamp,pending.start);'),
 ('        if(!returned)pending.start=0;', '        if(!returned){pending.start=0;(void)settings_pc225_end();}'),
 ('    out->touch_us=pending.timestamp;', '    out->pc_token=token;\n    out->touch_us=pending.timestamp;'),
 ('    uint64_t start=pending.start;', '    unsigned token=settings_pc225_end();\n    uint64_t start=pending.start;'),
 ('if(pthread_main_np()) {stopped=true;pending.start=0;}','if(pthread_main_np()) {stopped=true;pending.start=0;(void)settings_pc225_end();}')])
edit('settings_trace18.c',[
 ('#include "window_cpu223.h"','#include "window_cpu223.h"\n#include "tap_pc225.h"'),
 ('        report(line,n);\n    }\n}', '        report(line,n);\n        settings_pc225_report(r->pc_token,span->sequence,r->touch_us,r->window_us,span->nav_started_us);\n    }\n}'),
 ('    dispatch_async_f(trace_queue, NULL, started_report);','    settings_pc225_init(main_thread,trace_queue,report);\n    dispatch_async_f(trace_queue, NULL, started_report);')])
