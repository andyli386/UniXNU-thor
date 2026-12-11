#ifndef THOR_TAP_PC225_H
#define THOR_TAP_PC225_H
#include <stdint.h>
#include <dispatch/dispatch.h>
#include <mach/mach.h>

#define PC225_LOCAL __attribute__((visibility("hidden")))
PC225_LOCAL void settings_pc225_init(thread_t main_port, dispatch_queue_t diagnostic_queue,
    void (*write_line)(char *, int));
PC225_LOCAL void settings_pc225_arm(uint64_t touch_us, uint64_t window_us);
PC225_LOCAL unsigned settings_pc225_end(void);
PC225_LOCAL void settings_pc225_report(unsigned token, unsigned nav_id, uint64_t touch_us,
    uint64_t window_us, uint64_t push_us);
#endif
