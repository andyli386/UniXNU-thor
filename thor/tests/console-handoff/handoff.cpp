#include <atomic>
#include <cassert>
#include <cstdio>
#include <future>
#include <mutex>
#include <thread>

static std::mutex vcputc_lock;
static int vconsole_lck_grp, gc_x, gc_y;
static bool gc_initialized, in_panic;
static std::atomic<bool> gc_enabled;
static std::promise<void> writer_entered, permit_exit;
static std::atomic<unsigned> written;
static bool panic_active() { return in_panic; }
static bool lck_ticket_lock_try(std::mutex *lock, int *) { return lock->try_lock(); }
#define VCPUTC_LOCK_LOCK() vcputc_lock.lock()
#define VCPUTC_LOCK_UNLOCK() vcputc_lock.unlock()
#define FALSE false
#ifndef __unused
#define __unused __attribute__((unused))
#endif
static void gc_hide_cursor(int, int) {}
static void gc_show_cursor(int, int) {}
static void gc_putchar(char value) {
    if (value == 'x') {
        writer_entered.set_value();
        permit_exit.get_future().wait();
    }
    ++written;
}
#include "handoff.inc"

int main() {
    assert(vc_try_stop_boot_text());
    vc_finish_boot_text_handoff();
    gc_initialized = true;
    gc_enabled = true;
    std::thread writer([] { vcputc_options('x', false); });
    writer_entered.get_future().wait();
    assert(!vc_try_stop_boot_text());
    vcputc_options('y', false);
    assert(written == 0);
    permit_exit.set_value();
    writer.join();
    assert(written == 1);
    in_panic = true;
    vcputc_options('p', false);
    assert(written == 2);
    in_panic = false;
    vc_finish_boot_text_handoff();
    vcputc_options('z', false);
    assert(written == 3 && gc_enabled);
    assert(vc_try_stop_boot_text() && !gc_enabled);
    vc_finish_boot_text_handoff();
    vcputc_options('z', false);
    assert(written == 3);
    std::puts("PASS: early console, in-flight writer, busy return, pending output gate, panic output, cancellation and completed handoff");
}
