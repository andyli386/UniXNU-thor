from pathlib import Path
p=Path(__file__).resolve().parent/'candidate'
f=p/'settings_trace18.c';s=f.read_text()
def change(old,new):
 global s
 assert s.count(old)==1,(s.count(old),old[:60]);s=s.replace(old,new)
change('#include "navigation_completion185.h"','#include "navigation_completion185.h"\n#include "window_cpu223.h"')
change('uint64_t nav_started_us, nav_native_end_us;','uint64_t nav_started_us, nav_native_end_us;\n    struct window_cpu_receipt window_cpu;\n    bool window_cpu_reported; /* trace_queue only */')
change('static dispatch_queue_t trace_queue;','uint64_t settings_trace_uptime223(void) { return uptime_us(); }\nstatic dispatch_queue_t trace_queue;')
anchor='    report(line, n);\n}\n\nstatic void navigation_finished'
change(anchor,'''    report(line, n);
    if (span->window_cpu.touch_us && !span->window_cpu_reported) {
        const struct window_cpu_receipt *r=&span->window_cpu;
        span->window_cpu_reported=true;
        n=snprintf(line,sizeof(line),TRACE_PREFIX
            "windowcpu223 id=%u tid=%" PRIu64 " ui_touch_us=%" PRIu64 " window_us=%" PRIu64
            " push_us=%" PRIu64 " main_cpu_us=%" PRId64 " send_wall_us=%" PRId64
            " send_cpu_us=%" PRId64 " in_window=%u", span->sequence,span->thread_id,
            r->touch_us,r->window_us,span->nav_started_us,r->cpu_us,r->send_wall_us,r->send_cpu_us,r->in_window);
        report(line,n);
    }
}

static void navigation_finished''')
change('    if (navigation)\n        span->nav_started_us = uptime_us();','''    if (navigation) {
        span->nav_started_us = uptime_us();
        if(method==NAV_PUSH)match_window_cpu223(span->nav_started_us,&span->window_cpu);
        if(slot+1==TRACE_NAV_SPANS)stop_window_cpu223();
    }''')
change('    uintptr_t added = 0;', '''    if(pthread_main_np() && atomic_load_explicit(&qualified[UIKIT_IMAGE],memory_order_acquire))
        install_window_cpu223();
    uintptr_t added = 0;''')
f.write_text(s)
f=p/'build-settings-trace.sh';f.write_text(f.read_text().replace('general_prefetch223.m -o','general_prefetch223.m window_cpu223.m -o'))
