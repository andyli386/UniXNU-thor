from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
source = here.parent / 'device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp'
text = source.read_text()
start = text.index('        static unsigned desktopSlowRetireCount, desktopSlowWaitCount;')
end = text.index('\n#endif\n        native_adreno_wait_outer[0]', start)
prefix = r'''
#include <cassert>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>

static unsigned emitted;
static void IOLog(const char *, ...) __attribute__((format(printf, 1, 2)));
static void IOLog(const char *fmt, ...) {
    char message[768] = {};
    va_list args;
    va_start(args, fmt);
    int bytes = vsnprintf(message, sizeof(message), fmt, args);
    va_end(args);
    assert(bytes > 0 && bytes < sizeof(message));
    assert(strstr(message, "PONG GPU WAIT V167: pid=41 fence=3305 status=0x0 request_ns=100000000 "));
    assert(strstr(message, "entry_us=169129000 first_gate_us=169129040 "));
    assert(strstr(message, "qualified_us=169129359 acquire_us=169129361/"));
    ++emitted;
}
struct BoTiming {
    static bool take(unsigned &count, unsigned cap) {
        if (count >= cap) return false;
        ++count;
        return true;
    }
};
static unsigned pong_adreno_irq_generation() { return 99; }
static void traceWait(bool desktopTiming, uint64_t submitted, uint64_t acquired, uint64_t waited) {
    const unsigned trace_pid = 41, status = 0, irq_entry = 98, irq_after_wake = 0;
    const uint64_t requested_ns = 100000000, began = 169129000, first_gate_us = 169129040;
    const uint64_t final_gate_us = 169129040, return_us = 169131000, last_wake_us = 0;
    const uint64_t gate_max_us = 7, dispatch_max = 1900, sleep_max = 0;
    const uint64_t gate_max = gate_max_us;
    const struct { uint64_t poll_us, block_us; } origins{began, 0};
    const struct { uint64_t fence; } poll{3305};
    const struct { uint64_t submit_us, acquire_end_us, acquire_begin_us, first_read_us, qualified_us; }
        trace{submitted, acquired, 169129361, 169129359, 169129359};
'''
suffix = r'''
}
int main() {
    traceWait(false, 1, 34000, 50000);
    traceWait(true, 34000, 1, 15000);
    traceWait(true, 1, 33000, 15999);
    traceWait(true, 0, 100000, 1);
    assert(emitted == 0);
    for (unsigned i=0; i<80; ++i) traceWait(true, 169129000, 169129900, 16000);
    assert(emitted == 48);
    // Actual replay trigger: short external call, but a late retirement.
    for (unsigned i=0; i<80; ++i) traceWait(true, 169082000, 169130976, 2000);
    assert(emitted == 96);
    std::puts("PASS v167 trace gates, separate 48-event budgets, late short wait and printf format");
}
'''
with tempfile.TemporaryDirectory(dir=here) as directory:
    program = Path(directory) / 'trace.cpp'
    binary = Path(directory) / 'trace'
    program.write_text(prefix + text[start:end] + '\n' + suffix)
    subprocess.run(['/usr/bin/clang++', '-std=c++17', '-Werror=format',
                    '-fsanitize=address,undefined', str(program), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
