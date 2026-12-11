from pathlib import Path
import subprocess
import tempfile

patches = Path(__file__).resolve().parent
out = patches.parent
def source(root):
    base = root / 'device/drivers/PongAdreno/submit/NativeAdrenoPublish.cpp'
    text = base.read_text()
    start = text.index('        uint64_t waited=0,gate_max=0,dispatch_max=0,sleep_max=0;')
    end = text.index('\n#if PONG_GUEST_22H374\n        /* Print only selected wait calls', start)
    return text[start:end]

stubs = r'''
#include <cassert>
#include <cstddef>
#include <cstdint>
#include <cstdio>

#define PONG_GUEST_22H374 0
using IOReturn = int;
constexpr int kIOReturnTimeout = 1, kIOReturnNotReady = 2;
enum class Scenario { Raced, Closing, Pending, Zero, Legacy };
static Scenario scenario;
static bool completed, lock;
static unsigned dispatches, advisoryChecks, generationSleeps, legacySleeps;
static uint64_t simulatedTime;

struct Wait { uint64_t fence = 1, timeout_ns = 0; };
struct Clock {
    void *cookie;
    uint64_t (*now_us)(void *);
    int (*idle)(void *);
    bool (*idle_if_fence_pending)(void *, uint32_t);
};
struct Ring {
    bool fencePending(uint32_t) const { return !completed && scenario != Scenario::Legacy; }
};
struct Core {
    IOReturn dispatch(uint32_t, Wait *, size_t, void *, size_t, const Clock *) {
        assert(lock);
        ++dispatches;
        return completed ? 0 : kIOReturnTimeout;
    }
};
static Core core;
struct Connection {
    bool live_ = true, closing_ = false;
    Core *core_ = &core;
};
static Connection client;
static Ring ring;
static struct { Clock clock{}; bool *lock = &::lock; Ring *ring = &::ring; } g;
static uint64_t native_adreno_wait_outer[4];
static uint64_t now(void *) { return simulatedTime++; }
static int legacyIdle(void *) { assert(!lock); ++legacySleeps; simulatedTime += 1000; return 0; }
static bool generationIdle(void *, uint32_t fence) {
    assert(!lock);
    ++advisoryChecks;
    if ((scenario == Scenario::Raced || scenario == Scenario::Closing) && advisoryChecks == 1) {
        // Simulate an inconclusive advisory read: the locked poll must decide.
        return false;
    }
    if (!ring.fencePending(fence)) return false;
    ++generationSleeps;
    simulatedTime += 1000;
    return true;
}
static bool pong_adreno_native_healthy() { return true; }
static void IOLockLock(bool *gate) { assert(!*gate); *gate = true; }
static void IOLockUnlock(bool *gate) {
    assert(*gate);
    *gate = false;
    if (dispatches != 1) return;
    if (scenario == Scenario::Raced) completed = true;
    if (scenario == Scenario::Closing) client.closing_ = true;
}
'''
previous = source(out.parent / 'v165-graphics-cellular')
current = source(out)
harness = r'''
static void run(Scenario which, bool updated) {
    scenario = which;
    client = {};
    completed = lock = false;
    dispatches = advisoryChecks = generationSleeps = legacySleeps = 0;
    simulatedTime = 0;
    g.clock = {nullptr, now, legacyIdle, which == Scenario::Legacy ? nullptr : generationIdle};
    auto *connection = &client;
    const uint32_t method = 0;
    void *output = nullptr;
    const size_t output_size = 0;
    IOReturn status = -1;
    Wait poll;
    const Clock *wait_clock = &g.clock;
    const uint64_t began = g.clock.now_us(g.clock.cookie);
    const uint64_t timeout_us = which == Scenario::Zero ? 0 : 3000;
    if (updated) {
    CURRENT
    } else {
    PREVIOUS
    }
    if (which == Scenario::Raced || which == Scenario::Closing) {
        assert(dispatches == (which == Scenario::Closing ? 1 : 2));
        assert(generationSleeps == 0);
        assert(status == (which == Scenario::Closing ? kIOReturnNotReady : 0));
        assert(legacySleeps == (updated ? 0 : 1));
        assert(updated ? simulatedTime < 30 : simulatedTime > 1000);
    } else if (which == Scenario::Pending) {
        assert(status == kIOReturnTimeout && dispatches == 1 && generationSleeps == 3 && legacySleeps == 0);
    } else if (which == Scenario::Zero) {
        assert(status == kIOReturnTimeout && dispatches == 1 && generationSleeps == 0 && legacySleeps == 0);
    } else {
        assert(status == kIOReturnTimeout && dispatches == 4 && generationSleeps == 0 && legacySleeps == 3);
    }
}
int main() {
    for (Scenario scenario : {Scenario::Raced, Scenario::Closing, Scenario::Pending, Scenario::Zero, Scenario::Legacy}) {
        run(scenario, false);
        run(scenario, true);
    }
    std::puts("PASS extracted v165/v166 wait loops: fence-complete window, close, deadline, zero, and legacy waits");
}
'''
with tempfile.TemporaryDirectory(dir=patches) as directory:
    source_file = Path(directory) / 'test.cpp'
    binary = Path(directory) / 'test'
    source_file.write_text('#include <initializer_list>\n' + stubs + harness.replace('CURRENT', current).replace('PREVIOUS', previous))
    subprocess.run(['/usr/bin/clang++', '-std=c++17', '-O1', '-fsanitize=address,undefined',
                    str(source_file), '-o', str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
