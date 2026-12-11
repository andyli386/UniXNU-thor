// SPDX-License-Identifier: BSD-2-Clause-Patent
// Included inside PongPlatformResources.cpp's anonymous namespace.
#include "ThorModemDdrStats.h"

static void thorModemDdrSample()
{
    static unsigned attempted;
    if (__atomic_exchange_n(&attempted, 1u, __ATOMIC_ACQ_REL)) return;
    auto aoss = thorMapModemRange(0x0c300000, kThorAossRamBytes);
    auto ipcc = aoss ? thorMapModemRange(0x0ed18000, 0x1000) : nullptr;
    if (!ipcc) {
        if (aoss) aoss->release();
        IOLog("THOR MODEM DDR V185: query=transport-map-failed\n");
        return;
    }
    auto *ram = reinterpret_cast<volatile uint32_t *>(aoss->getVirtualAddress());
    auto *send = reinterpret_cast<volatile uint32_t *>(ipcc->getVirtualAddress() + QCOM_IPCC_SEND);
    auto read = [ram](unsigned i) {
        const uint32_t value = ram[i];
        __asm__ volatile("dmb oshld" ::: "memory");
        return value;
    };
    auto write = [ram](unsigned i, uint32_t value) {
        ram[i] = value;
        __asm__ volatile("dsb oshst" ::: "memory");
    };
    auto kick = [send]() {
        *send = qcom_ipcc_id(QCOM_IPCC_CLIENT_AOP, QCOM_IPCC_SIGNAL_GLINK_QMP);
        __asm__ volatile("dsb oshst" ::: "memory");
    };
    auto memory = IODeviceMemory::withRange(kThorDdrPageBase, kThorDdrPageBytes);
    auto stats = memory ? memory->map(kIOMapAnywhere | kIOMapInhibitCache | kIOMapReadOnly) : nullptr;
    if (memory) memory->release();
    const bool mapped = stats && stats->getVirtualAddress() && stats->getLength() == kThorDdrPageBytes;
    const auto *page = mapped ? reinterpret_cast<volatile const uint32_t *>(stats->getVirtualAddress()) : nullptr;
    auto readStats = [page](unsigned i) {
        const uint32_t value = page[i];
        __asm__ volatile("dmb oshld" ::: "memory");
        return value;
    };
    ThorDdrVotes before{}, after{};
    const char *prior = mapped ? thorDdrVotes(readStats, before) : "stats-map-failed";
    uint64_t deadline = 0;
    clock_interval_to_deadline(1000, kMillisecondScale, &deadline);
    auto wait = [deadline]() {
        if (mach_absolute_time() >= deadline) return false;
        IOSleep(1);
        return mach_absolute_time() < deadline;
    };
    const char *query = thorDdrRequest(read, write, kick, wait);
    ipcc->release();
    aoss->release();
    const char *result = query ? "no-ack" : (mapped ? thorDdrVotes(readStats, after) : "stats-map-failed");
    if (stats) stats->release();
    if (result) {
        IOLog("THOR MODEM DDR V185: query=%s stats=%s\n", query ? query : "acked", result);
        return;
    }
    unsigned absent = 0, invalid = 0, changed = 0;
    const bool comparable = !prior && before.offset == after.offset && before.modes == after.modes;
    for (unsigned i = 0; i < kThorDdrDrivers; ++i) {
        if (after.rows[i] == kThorDdrAbsent) absent |= 1u << i;
        if (after.rows[i] == kThorDdrInvalid) invalid |= 1u << i;
        if (comparable && after.rows[i] != before.rows[i]) changed |= 1u << i;
    }
    IOLog("THOR MODEM DDR V185: query=acked stats=stable offset=%#x modes=%u drivers=%u "
          "absent=%#x invalid=%#x comparable=%u changed=%#x\n", after.offset, after.modes,
          kThorDdrDrivers, absent, invalid, unsigned(comparable), changed);
    for (unsigned i = 0; i < kThorDdrDrivers; i += 6)
        IOLog("THOR MODEM DDR V185: first_drv=%u raw=%08x,%08x,%08x,%08x,%08x,%08x\n",
              i, after.rows[i], after.rows[i + 1], after.rows[i + 2], after.rows[i + 3],
              after.rows[i + 4], after.rows[i + 5]);
}
