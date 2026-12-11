#!/usr/bin/env python3
import shutil
import subprocess
import sys
from pathlib import Path

root, work = map(Path, sys.argv[1:])
xnu = work / 'xnu'
power = work / 'power'
xnu_files = ('osfmk/arm/arm_init.c', 'iokit/Kernel/IOStartIOKit.cpp')
power_files = ('QcomSmem.c', 'QcomSmem.h', 'PongPlatformResources.cpp')


def copy_baseline(source, target, names):
    target.mkdir()
    subprocess.run(['git', 'init', '-q', target], check=True)
    for name in names:
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, path)
    subprocess.run(['git', '-C', target, 'add', *names], check=True)


def replace(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise RuntimeError(f'{path}: expected one insertion point for {old[:45]!r}')
    path.write_text(source.replace(old, new))


copy_baseline(root / 'build-tree/.cache/xnu-work', xnu, xnu_files)
copy_baseline(root / 'device/drivers/PongPower', power, power_files)
arm = xnu / 'osfmk/arm/arm_init.c'
replace(arm, '#if defined(PONG) && defined(XNU_PONG_RAMOOPS_CONSOLE) && XNU_PONG_RAMOOPS_CONSOLE\nextern',
'''#if defined(PONG)
bool thor_modem_smem_admitted;
#endif

#if defined(PONG) && defined(XNU_PONG_RAMOOPS_CONSOLE) && XNU_PONG_RAMOOPS_CONSOLE
extern''')
replace(arm,
'''                                printf("THOR MODEM V158: prereqs=fdt-verified crc=%08x hardware=unprobed\\n",
''',
'''                                /* Admit only Thor's fixed SMEM carveout and inbound edge.
                                 * The late IOKit probe consumes this admission once. */
                                thor_modem_smem_admitted = cell[4] == 0x80900000 &&
                                    cell[5] == 0x200000 && cell[22] == 1 && cell[23] == 435;
                                printf("THOR MODEM V158: prereqs=fdt-verified crc=%08x hardware=unprobed\\n",
''')
iokit = xnu / 'iokit/Kernel/IOStartIOKit.cpp'
replace(iokit, 'extern void OSlibkernInit(void);\n',
'''extern void OSlibkernInit(void);

#if defined(PONG)
extern bool thor_modem_smem_admitted;
extern void pong_thor_mss_probe(void) __attribute__((weak_import));
#endif
''')
replace(iokit, '\t\tpanic("Failed to start IOService matching");\n\t}\n',
'''		panic("Failed to start IOService matching");
	}

#if defined(PONG)
	if (thor_modem_smem_admitted) {
		if (pong_thor_mss_probe) {
			pong_thor_mss_probe();
		} else {
			IOLog("THOR MODEM V159: observation-only state=probe-unavailable\\n");
		}
	}
#endif
''')
header = power / 'QcomSmem.h'
replace(header, '    QcomSmemMissing = -7,\n',
'''    QcomSmemMissing = -7,
    QcomSmemUnpublished = -8,
    QcomSmemNoSignal = -9,
    QcomSmemInvalidSignal = -10,
    QcomSmemUnstable = -11,
''')
replace(header, 'uint32_t qcom_smem_read32(const QcomSmem *smem, uint32_t offset);\n',
'''/* Snapshot Thor's private APSS/MSS item 435 and decode slave-kernel bit 1. */
int qcom_smem_mss_ready(const QcomSmem *smem, uint32_t *ready);

uint32_t qcom_smem_read32(const QcomSmem *smem, uint32_t offset);
''')
source = power / 'QcomSmem.c'
replace(source, '#include "QcomSmem.h"\n', '#include "QcomSmem.h"\n#include "QcomSmp2p.h"\n')
replace(source, 'int qcom_smem_alloc(const QcomSmem *smem,',
'''/* Snapshot the remote-owned allocation bounds and item header exactly once.
 * The MSS probe intentionally uses the uncached private item layout. */
static int find_mss_inbound(const QcomSmem *smem, const QcomSmemPartition *part,
    uint32_t *offset, uint32_t *length)
{
    const uint32_t end = rd(smem, part->offset + 12);
    const uint32_t cached = rd(smem, part->offset + 16);
    if (end < PART_HEADER || end > cached || cached > part->size) {
        return QcomSmemCorrupt;
    }
    uint32_t at = PART_HEADER;
    for (unsigned count = 0; at < end; ++count) {
        if (count >= 4096 || (at & 3) || !fits(at, ENTRY, end)) {
            return QcomSmemCorrupt;
        }
        const uint32_t address = part->offset + at;
        const uint32_t id = rd(smem, address);
        const uint32_t bytes = rd(smem, address + 4);
        const uint32_t pads = rd(smem, address + 8);
        const uint64_t data = (uint64_t)at + ENTRY + (pads >> 16);
        const uint32_t padding_data = pads & 0xffff;
        if ((id & 0xffff) != CANARY || padding_data > bytes ||
            (data & 3) || !fits(data, bytes, end)) {
            return QcomSmemCorrupt;
        }
        if ((id >> 16) == 435) {
            *offset = part->offset + (uint32_t)data;
            *length = bytes - padding_data;
            return QcomSmemOk;
        }
        at = (uint32_t)data + bytes;
    }
    return QcomSmemMissing;
}

static void smem_snapshot_barrier(void)
{
#if defined(__aarch64__) && defined(KERNEL)
    __asm__ volatile("dmb oshld" ::: "memory");
#endif
}

int qcom_smem_mss_ready(const QcomSmem *smem, uint32_t *ready)
{
    if (!ready) {
        return QcomSmemInvalidSignal;
    }
    *ready = 0;
    QcomSmemPartition part;
    int status = qcom_smem_partition(smem, QCOM_SMEM_HOST_APPS, 1, &part);
    if (status) {
        return status;
    }
    uint32_t data, bytes;
    status = find_mss_inbound(smem, &part, &data, &bytes);
    if (status) {
        return status;
    }

    const uint32_t header_bytes = 20, entry_bytes = 20;
    if (bytes < header_bytes) {
        return QcomSmemInvalidSignal;
    }
    const uint32_t magic = rd(smem, data);
    const uint32_t version = rd(smem, data + 4);
    if (!magic || !(version & 0xff)) {
        return QcomSmemUnpublished;
    }
    smem_snapshot_barrier();
    const uint32_t pids = rd(smem, data + 8);
    const uint32_t counts = rd(smem, data + 12);
    const uint32_t capacity = counts & 0xffff;
    const uint32_t valid = counts >> 16;
    if (magic != QCOM_SMP2P_MAGIC || (version & 0xff) != QCOM_SMP2P_VERSION ||
        pids != 1 || !capacity || capacity > QCOM_SMP2P_MAX_ENTRIES ||
        valid > capacity || !fits(header_bytes, valid * entry_bytes, bytes)) {
        return QcomSmemInvalidSignal;
    }

    uint32_t matches = 0, value = 0;
    for (uint32_t i = 0; i < valid; ++i) {
        const uint32_t at = data + header_bytes + i * entry_bytes;
        /* Four little-endian words of the NUL-padded name "slave-kernel". */
        if (rd(smem, at) == 0x76616c73u && rd(smem, at + 4) == 0x656b2d65u &&
            rd(smem, at + 8) == 0x6c656e72u && rd(smem, at + 12) == 0) {
            value = rd(smem, at + 16);
            ++matches;
        }
    }
    smem_snapshot_barrier();
    if (rd(smem, data) != magic || rd(smem, data + 4) != version ||
        rd(smem, data + 8) != pids || rd(smem, data + 12) != counts) {
        return QcomSmemUnstable;
    }
    if (matches != 1) {
        return matches ? QcomSmemInvalidSignal : QcomSmemNoSignal;
    }
    *ready = (value >> 1) & 1;
    return QcomSmemOk;
}

int qcom_smem_alloc(const QcomSmem *smem,''')
mapper = power / 'PongPlatformResources.cpp'
replace(mapper, '#include "PongPlatformResources.h"\n',
'''#include "PongPlatformResources.h"
#include "QcomSmem.h"
''')
old = 'extern "C" void pong_rpmh_init(void) {'
replace(mapper, old,
'''/* Snapshot existing MSS state after IOKit mapping is ready. This does not
 * negotiate SMP2P, ring an IPCC doorbell, or start the remote processor. */
extern "C" void pong_thor_mss_probe(void)
{
    constexpr uint64_t address = 0x80900000;
    constexpr uint32_t size = 0x200000;
    auto memory = IODeviceMemory::withRange(address, size);
    if (!memory) {
        IOLog("THOR MODEM V159: observation-only state=descriptor-failed\\n");
        return;
    }
    auto map = memory->map(kIOMapAnywhere | kIOMapInhibitCache | kIOMapReadOnly);
    memory->release();
    if (!map || !map->getVirtualAddress() || map->getLength() != size) {
        if (map) {
            map->release();
        }
        IOLog("THOR MODEM V159: observation-only state=map-failed\\n");
        return;
    }
    QcomSmem smem{reinterpret_cast<volatile uint8_t *>(map->getVirtualAddress()), size};
    uint32_t ready = 0;
    const int status = qcom_smem_mss_ready(&smem, &ready);
    map->release();
    if (status == QcomSmemOk) {
        IOLog("THOR MODEM V159: observation-only state=bit-observed item=435 ready_bit=%u\\n", ready);
        return;
    }
    const char *state = "invalid-layout";
    switch (status) {
    case QcomSmemNoTable: state = "no-toc"; break;
    case QcomSmemNoPartition: state = "no-apps-mss-partition"; break;
    case QcomSmemMissing: state = "uncached-item-missing"; break;
    case QcomSmemUnpublished: state = "inbound-not-published"; break;
    case QcomSmemNoSignal: state = "slave-kernel-missing"; break;
    case QcomSmemUnstable: state = "unstable-snapshot"; break;
    }
    IOLog("THOR MODEM V159: observation-only state=%s item=435 status=%d\\n", state, status);
}

''' + old)

for tree, name in ((xnu, 'thor-v159-mss-xnu.patch'), (power, 'thor-v159-mss-power.patch')):
    subprocess.run(['git', '-C', tree, 'diff', '--check'], check=True)
    (work / name).write_bytes(subprocess.check_output(['git', '-C', tree, 'diff', '--']))
