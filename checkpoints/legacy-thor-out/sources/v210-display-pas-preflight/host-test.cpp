#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <thread>
static bool held, cold, acked, rails;
static std::atomic<unsigned> checked{}, reads{}, writes{}, floorCalls{}, fwCalls{};
enum { QcomSmemOk = 0, QcomSmemMissing = -7 };
static constexpr char kThorModemOnPacket[64]{};
static bool thorModemIccHeld() { ++checked; return held; }
static const char *thorReadMss(int &host, uint32_t &stop, int &remote, uint32_t &ready) {
    ++reads; host=0; stop=0; remote=cold ? QcomSmemMissing : QcomSmemOk; ready=cold ? 0u : 1u; return nullptr;
}
static const char *thorAossRequest(const char*, bool &published) { ++writes; published=true; return acked ? nullptr : "timeout"; }
static bool thorModemAcquireRails() { ++floorCalls; return rails; }
static void pong_thor_pas4_resources_ready() { ++fwCalls; }
static uint64_t mach_absolute_time() { return 0; }
static void absolutetime_to_nanoseconds(uint64_t, uint64_t *n) { *n=0; }
static void IOLog(const char*, ...) {}

enum ThorAossPrerequisite : unsigned {
    kThorMssMetadata = 1,
    kThorMssChannel = 2,
};
static bool thorModemMayRequest(unsigned &state, ThorAossPrerequisite event)
{
    const unsigned previous = __atomic_fetch_or(&state, unsigned(event), __ATOMIC_ACQ_REL);
    return previous != (kThorMssMetadata | kThorMssChannel) &&
           (previous | unsigned(event)) == (kThorMssMetadata | kThorMssChannel);
}
static void thorModemRequestLoadState(ThorAossPrerequisite event)
{
    static unsigned prerequisites;
    if (!thorModemMayRequest(prerequisites, event)) return;
    // The regular display build needs an owned ICC path before PAS4 can run.
    // A load-on vote and shared ARC floors can otherwise outlive this attempt.
    if (!thorModemIccHeld()) {
        IOLog("THOR MODEM LOAD: deferred before load-on, ICC ownership unavailable\n");
        return;
    }
    int hostStatus = 0, remoteStatus = 0;
    uint32_t stop = 0, ready = 0;
    const char *failure = thorReadMss(hostStatus, stop, remoteStatus, ready);
    if (!failure) {
        if (hostStatus != QcomSmemOk) failure = "host-signal-unavailable";
        else if (stop) failure = "host-stop-asserted";
        else if (remoteStatus == QcomSmemOk)
            failure = ready ? "remote-ready" : "existing-remote-ready-clear-owner-unknown";
        else if (remoteStatus != QcomSmemMissing) failure = "remote-snapshot-unverified";
    }
    if (failure) {
        IOLog("THOR MODEM LOAD V186: request=not-sent state=%s host=%d stop=%d remote=%d ready=%d\n",
              failure, hostStatus, hostStatus == QcomSmemOk ? int(stop) : -1,
              remoteStatus, remoteStatus == QcomSmemOk ? int(ready) : -1);
        return;
    }
    bool published = false;
    const uint64_t begin = mach_absolute_time();
    const char *result = thorAossRequest(kThorModemOnPacket, published);
    uint64_t elapsedNs = 0;
    absolutetime_to_nanoseconds(mach_absolute_time() - begin, &elapsedNs);
    IOLog("THOR MODEM LOAD V186: request=on bytes=%u published=%u ack=%u result=%s attempt=1 elapsed_us=%llu\n",
          unsigned(sizeof(kThorModemOnPacket)), unsigned(published), unsigned(!result),
          result ? result : "aop-consumed", (unsigned long long)(elapsedNs / 1000));
    if (!result && thorModemAcquireRails()) pong_thor_pas4_resources_ready();
}
int main(int argc,char **argv) {
    assert(argc==6); held=atoi(argv[1]); const unsigned order=atoi(argv[2]);
    cold=atoi(argv[3]); acked=atoi(argv[4]); rails=atoi(argv[5]);
    auto signal=[](ThorAossPrerequisite event){ for(unsigned i=0; i<12; ++i) thorModemRequestLoadState(event); };
    if(order==2){ std::thread a(signal,kThorMssMetadata), b(signal,kThorMssChannel); a.join(); b.join(); }
    else { signal(order ? kThorMssChannel : kThorMssMetadata); assert(!writes && !checked);
           signal(order ? kThorMssMetadata : kThorMssChannel); }
    assert(checked==1 && reads==unsigned(held) && writes==unsigned(held&&cold));
    assert(floorCalls==unsigned(held&&cold&&acked) && fwCalls==unsigned(held&&cold&&acked&&rails));
    return 0;
}
