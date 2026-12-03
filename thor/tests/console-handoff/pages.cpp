#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>
#include <cstddef>

static constexpr uint64_t THOR_WITNESS_PANIC_PAGE_US = 15000000;
static uint64_t clock_value, step;
static unsigned waits;
static std::vector<unsigned> shown;
static std::vector<uint64_t> times;
static void mock_wfe() { ++waits; clock_value += step; }
#define __builtin_arm_wfe mock_wfe
static uint64_t mach_absolute_time() { return clock_value; }
static uint64_t thor_witness_micros(uint64_t ticks) { return ticks; }
static void thor_witness_page(const char *, const char *, size_t, unsigned first,
                              unsigned rows, unsigned page, unsigned count) {
    assert(first == rows * page && page < count);
    shown.push_back(page);
    times.push_back(clock_value);
    clock_value += 200000;  // writing a page takes time
}
#include "pages.inc"
static void trial(unsigned pages, uint64_t interval, const std::vector<unsigned> &expected) {
    waits = 0; shown.clear(); times.clear(); clock_value = 9000000000ULL; step = interval;
    thor_witness_panic_pages("panic", 5, 18, pages);
    assert(shown == expected);
    for (size_t i = 1; i < times.size(); ++i) {
        assert(times[i] - times[i-1] >= THOR_WITNESS_PANIC_PAGE_US);
    }
    assert(pages > 1 ? waits >= pages : waits == 0);
}
int main() {
    trial(1, 1000000, {0});
    trial(3, 1000000, {0,1,2,0});
    trial(3, 120000000, {0,1,2,0});
    std::puts("PASS: one page, full three-page pass, late events, relative dwell and finite redraw count");
}
