#include <cassert>
#include <cstddef>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using IOReturn = int;
constexpr IOReturn kIOReturnSuccess = 0;
constexpr IOReturn kIOReturnNotReady = 1;
constexpr IOReturn kIOReturnBadArgument = 2;
constexpr int THREAD_UNINT = 1, THREAD_CALL_PRIORITY_KERNEL_HIGH = 2, THREAD_CALL_OPTIONS_ONCE = 3;
enum NativeAdrenoCacheOperation {NativeAdrenoClean, NativeAdrenoInvalidate};
struct NativeAdrenoPhysicalSpan {size_t offset; uint64_t physical; size_t bytes;};
struct IOLock {bool held;};
using thread_call_param_t = void *;
using thread_call_t = void (*)(thread_call_param_t,thread_call_param_t);
static unsigned boot_value = 0, allocation_attempts = 0, logged_request = 0;
static bool boot_available = false, allocate_worker = true, run_worker_inline = false;
static IOLock test_lock{};
static thread_call_t queued_worker = nullptr;
static std::string logged_mode;
static uint64_t native_adreno_cache_batches[3]{};
static constexpr size_t kPhysicalBatchBytes = 64 * 4096;
static constexpr size_t kPhysicalPageBytes = 4096;
struct Range {size_t from; size_t to; NativeAdrenoCacheOperation op; bool indexed;};
static std::vector<Range> ranges;
static unsigned sleep_count = 0;

static bool PE_parse_boot_argn(const char *name, void *result, size_t size)
{
    assert(std::strcmp(name, "pong_gpu_cache_parallel") == 0 && size == sizeof(unsigned));
    if (boot_available) std::memcpy(result, &boot_value, sizeof boot_value);
    return boot_available;
}
static void IOLog(const char *message, ...)
{
    if (!std::strstr(message, "V173: mode=")) return;
    va_list args;
    va_start(args, message);
    logged_mode = va_arg(args, const char *);
    logged_request = va_arg(args, unsigned);
    va_end(args);
}
static IOLock *IOLockAlloc() { return &test_lock; }
static void IOLockFree(IOLock *lock) { assert(!lock->held); }
static void IOLockLock(IOLock *lock) { assert(!lock->held); lock->held = true; }
static void IOLockUnlock(IOLock *lock) { assert(lock->held); lock->held = false; }
static bool IOLockTryLock(IOLock *lock)
{
    if (lock->held) return false;
    IOLockLock(lock);
    return true;
}
static void IOLockSleep(IOLock *lock, bool *, int)
{
    assert(lock->held);
    ++sleep_count;
    assert(false && "bounded mock must not block");
}
static void IOLockWakeup(IOLock *lock, bool *, bool) { assert(lock->held); }
static thread_call_t thread_call_allocate_with_options(thread_call_t worker, void *, int priority, int options)
{
    assert(priority == THREAD_CALL_PRIORITY_KERNEL_HIGH && options == THREAD_CALL_OPTIONS_ONCE);
    ++allocation_attempts;
    return allocate_worker ? worker : nullptr;
}
static bool thread_call_enter(thread_call_t worker)
{
    queued_worker = worker;
    return false;
}
static uint64_t mach_absolute_time() { return 0; }
static void absolutetime_to_nanoseconds(uint64_t began, uint64_t *elapsed) { *elapsed = began; }
static void noteMaintenance(uint64_t, size_t) {}
static IOReturn maintainPhysicalRange(const NativeAdrenoPhysicalSpan *, size_t count,
    size_t start, size_t end, NativeAdrenoCacheOperation op, uint64_t &batches, bool indexed)
{
    assert(count == 4600 && start < end);
    ranges.push_back({start, end, op, indexed});
    batches = (end - start + kPhysicalBatchBytes - 1) / kPhysicalBatchBytes;
    if (run_worker_inline && queued_worker) {
        auto worker = queued_worker;
        queued_worker = nullptr;
        worker(nullptr,nullptr);
    }
    return kIOReturnSuccess;
}
#include "worker-exact.inc"

int main()
{
    auto reset = [] {
        parallelCacheLock = nullptr;
        parallelCacheCall = nullptr;
        parallelCacheWork = nullptr;
        queued_worker = nullptr;
        test_lock.held = false;
        allocation_attempts = 0;
        logged_mode.clear();
        boot_available = true;
        allocate_worker = true;
        run_worker_inline = false;
        sleep_count = 0;
        ranges.clear();
    };
    const auto bytes = size_t(4600) * kPhysicalPageBytes;
    std::vector<NativeAdrenoPhysicalSpan> spans(4600);
    const auto execute = [&] {
        assert(NativeAdrenoMaintainPhysicalSpans(spans.data(), spans.size(), 0, bytes,
            NativeAdrenoInvalidate, bytes) == kIOReturnSuccess);
        assert(sleep_count == 0 && !test_lock.held && !parallelCacheWork);
        for (const auto &range : ranges) assert(range.indexed && range.op == NativeAdrenoInvalidate);
    };
    const auto checkSingle = [&] {
        execute();
        assert(ranges.size() == 1 && ranges[0].from == 0 && ranges[0].to == bytes);
        assert(!queued_worker);
    };
    reset();
    boot_available = false;
    boot_value = 1;
    publish_for_test(true);
    assert(logged_mode == "single" && logged_request == 0 && allocation_attempts == 0);
    checkSingle();
    for (const auto argument : {0u, 2u}) {
        reset();
        boot_value = argument;
        publish_for_test(true);
        assert(logged_mode == "single" && logged_request == 0 && allocation_attempts == 0);
        checkSingle();
    }
    reset();
    boot_value = 1;
    publish_for_test(false);
    assert(logged_mode.empty() && allocation_attempts == 0);
    checkSingle();
    reset();
    boot_value = 1;
    allocate_worker = false;
    publish_for_test(true);
    assert(logged_mode == "single" && logged_request == 1 && allocation_attempts == 1);
    checkSingle();
    for (const auto worker_scheduled : {false, true}) {
        reset();
        boot_value = 1;
        run_worker_inline = worker_scheduled;
        publish_for_test(true);
        assert(logged_mode == "parallel" && logged_request == 1 && allocation_attempts == 1);
        execute();
        assert(ranges.size() == 2 && ranges[0].from == 0 && ranges[0].to == ranges[1].from &&
            ranges[1].to == bytes);
        if (!worker_scheduled) {
            assert(queued_worker);
            queued_worker(nullptr,nullptr);
            assert(ranges.size() == 2);
        }
    }
    std::puts("PASS absent/zero/invalid/other board/allocation failure use one complete indexed walk; explicit one preserves split and late worker behavior.");
}
