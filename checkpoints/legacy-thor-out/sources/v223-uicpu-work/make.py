from pathlib import Path
import hashlib,sys,difflib
w=Path(__file__).resolve().parent
src=Path(sys.argv[1]).read_text()
assert hashlib.sha256(src.encode()).hexdigest()=='b42e610e784b21e6dd77c283ceee809caab0d713b17a3fcf572e48cf415d1aab'
s=src
def edit(old,new):
    global s
    assert s.count(old)==1,old
    s=s.replace(old,new)
edit('#include <sys/sysctl.h>', '#include <sys/sysctl.h>\n#include <time.h>')
edit('    char controller[56];','''    char controller[56];
    uint64_t received_cpu_us;
    uint64_t push_cpu_us;
    uint64_t send_return_us;
    uint64_t send_return_cpu_us;''')
edit('static uint64_t last_touch_timestamp_us;', '''static uint64_t last_touch_timestamp_us;
static uint64_t last_touch_cpu_us;
static uint64_t last_send_return_us;
static uint64_t last_send_return_cpu_us;''')
edit('static void\nemit_receipt', '''// Both endpoints run on the Settings main thread. A failed CPU-clock read
// leaves the wall-clock and navigation receipts usable on their own.
static uint64_t
main_thread_cpu_us(void)
{
    struct timespec value;
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &value) != 0)
        return UINT64_MAX;
    return (uint64_t)value.tv_sec * 1000000 + (uint64_t)value.tv_nsec / 1000;
}

static long long
cpu_delta_us(uint64_t first, uint64_t last)
{
    if (first == UINT64_MAX || last == UINT64_MAX || last < first)
        return -1;
    return (long long)(last - first);
}

static void
emit_receipt''')
needle='        (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)length);'
edit(needle, needle+'''

    // A second short line preserves the legacy record, including its target.
    // A push during sendEvent has no completed delivery interval yet.
    long long send_wall = record->send_return_us ?
        (long long)(record->send_return_us - record->received_us) : -1;
    long long send_cpu = record->send_return_us ?
        cpu_delta_us(record->received_cpu_us, record->send_return_cpu_us) : -1;
    length = snprintf(line, sizeof(line),
        "Pong Settings: navcpu223 touch=%u recv_us=%llu push_us=%llu "
        "main_cpu_us=%lld send_wall_us=%lld send_cpu_us=%lld",
        record->touch_sequence, (unsigned long long)record->received_us,
        (unsigned long long)record->push_us,
        cpu_delta_us(record->received_cpu_us, record->push_cpu_us), send_wall, send_cpu);
    if (length > 0 && (size_t)length < sizeof(line))
        (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, line, (size_t)length);''')
edit('    last_touch_us = current_time_us();','''    last_touch_us = current_time_us();
    last_touch_cpu_us = main_thread_cpu_us();
    last_send_return_us = 0;''')
edit('    if (event && ((long', '    unsigned prior_sequence = touch_sequence;\n    if (event && ((long')
edit('    ++event_depth;', '''    unsigned delivered_sequence = touch_sequence;
    ++event_depth;''')
edit('    --event_depth;', '''    --event_depth;
    if (prior_sequence != delivered_sequence && delivered_sequence == touch_sequence &&
        last_touch_us) {
        last_send_return_cpu_us = main_thread_cpu_us();
        last_send_return_us = current_time_us();
    }''')
edit('            record->push_us = now;', '''            record->push_us = now;
            record->push_cpu_us = main_thread_cpu_us();
            record->received_cpu_us = last_touch_cpu_us;
            record->send_return_us = last_send_return_us;
            record->send_return_cpu_us = last_send_return_cpu_us;''')
(w/'settings-navigation-timing.c').write_text(s)
name='userland/checkpoints/thor-v158-ui/settings-navigation-timing.c'
(w/'0001-settings-main-thread-cpu.patch').write_text(''.join(difflib.unified_diff(src.splitlines(True),s.splitlines(True),'a/'+name,'b/'+name)))
print(hashlib.sha256(s.encode()).hexdigest())
