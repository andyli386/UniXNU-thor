from pathlib import Path
import difflib, shutil, sys
root = Path('/__THOR_ARCHIVE__/THOR_OUT')
old = root / 'v161-motion-rfs'
stage = root / 'v162-cell-staging'
stage.mkdir(exist_ok=True)
files = {'xnu': {}, 'power': {}}

def read(scope, name):
    base = old / ('build-tree/.cache/xnu-work' if scope == 'xnu' else 'device/drivers/PongPower')
    text = (base / name).read_text()
    files[scope][name] = [text, text]
    return text

def change(scope, name, text):
    files[scope][name][1] = text

def replace(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)

name = 'osfmk/arm/arm_init.c'
text = read('xnu', name)
text = replace(text, 'SECURITY_READ_ONLY_LATE(static uint64_t) thor_modem_dma_tail;',
    '''SECURITY_READ_ONLY_LATE(static uint64_t) thor_modem_dma_tail;
SECURITY_READ_ONLY_LATE(static uint64_t) thor_modem_metadata_dma;
SECURITY_READ_ONLY_LATE(static uint64_t) thor_modem_rmtfs_dma;''')
text = replace(text, 'bool thor_modem_get_boot_dma_ranges(uint64_t ranges[4]);',
    '''bool thor_modem_get_boot_dma_ranges(uint64_t ranges[4]);
bool thor_modem_dma_lease(unsigned kind, uint64_t bytes, uint64_t *address);

/* Publish only the exact leases accepted by the complete Thor boot validator.
 * Kind 0 is PAS metadata, kind 1 is the RMTFS shared buffer. */
bool
thor_modem_dma_lease(unsigned kind, uint64_t bytes, uint64_t *address)
{
    if (address == NULL) {
        return false;
    }
    *address = 0;
    if (kind == 0 && bytes == THOR_MODEM_METADATA_SIZE) {
        *address = thor_modem_metadata_dma;
    } else if (kind == 1 && bytes == THOR_MODEM_RMTFS_SIZE) {
        *address = thor_modem_rmtfs_dma;
    }
    return *address != 0;
}''')
text = replace(text, '    if (invalid || overlap) {\n        printf("THOR MODEM V160: dma=rejected',
    '''    if (!invalid && !overlap && !(missing & 3)) {
        thor_modem_metadata_dma = leases[0].base;
        thor_modem_rmtfs_dma = leases[1].base;
    }
    if (invalid || overlap) {
        printf("THOR MODEM V160: dma=rejected''')
change('xnu', name, text)

name = 'bsd/kern/kern_exec.c'
text = read('xnu', name)
text = replace(text, '''extern int pong_ufs_factory_nv(unsigned, uint64_t, void *, uint32_t, uint64_t *)
    __attribute__((weak_import));''',
    '''extern void pong_thor_rmtfs_preflight(void) __attribute__((weak_import));''')
text = replace(text, '''	uint64_t bytes = 0;
	const int error = pong_ufs_factory_nv(0, 0, NULL, 0, &bytes);
	printf("THOR RMTFS V161: live GPT metadata query status=%d slot0_bytes=%llu\\n",
	    error, (unsigned long long)bytes);''',
    '''	pong_thor_rmtfs_preflight();''')
text = replace(text, '''	if (pong_ufs_factory_nv == NULL) {
		printf("THOR RMTFS V161: live GPT metadata query unavailable\\n");''',
    '''	if (pong_thor_rmtfs_preflight == NULL) {
		printf("THOR RMTFS V162: read-only preflight unavailable\\n");''')
text = replace(text, '''	/* This size query transfers GPT metadata only. Keep the UFS
	 * transaction off the init task after the native Data mount. */''',
    '''	/* The read-only preflight shares the native UFS host. Keep its
	 * bounded transfers off the init task after the Data mount. */''')
text = replace(text, 'THOR RMTFS V161: live GPT metadata query allocation failed',
    'THOR RMTFS V162: read-only preflight allocation failed')
change('xnu', name, text)

name = 'PongLowDma.h'
text = read('power', name)
text = replace(text, '''namespace PongLowDma {
constexpr unsigned AudioOffset=0,AudioBytes=0x10000,UsbBytes=0x8000;''',
    '''extern "C" bool thor_modem_dma_lease(unsigned, uint64_t, uint64_t *) __attribute__((weak_import));

namespace PongLowDma {
constexpr unsigned AudioOffset=0,AudioBytes=0x10000,UsbBytes=0x8000;
constexpr unsigned ModemMetadataBytes = 0x10000, RmtfsBytes = 0x280000;

static inline bool modemMetadataAddress(uint64_t &result) {
    return thor_modem_dma_lease && thor_modem_dma_lease(0, ModemMetadataBytes, &result);
}

static inline bool rmtfsAddress(uint64_t &result) {
    return thor_modem_dma_lease && thor_modem_dma_lease(1, RmtfsBytes, &result);
}''')
change('power', name, text)

name = 'PongPlatformResources.cpp'
text = read('power', name)
text = replace(text, '#include "PongPlatformResources.h"',
    '#include "PongLowDma.h"\n#include "PongPlatformResources.h"')
text = replace(text, '\nextern "C" void pong_rpmh_init(void) {',
    '''
extern "C" int pong_ufs_factory_nv(unsigned, uint64_t, void *, uint32_t, uint64_t *)
    __attribute__((weak_import));

/* Verify the addresses a modem consumer would use without mapping or
 * sharing them. Probe one block at either end of every factory NV slot.
 * The same partition-sized query and read ABI feeds Pong's RAM shadow. */
extern "C" void pong_thor_rmtfs_preflight(void)
{
    uint64_t metadata = 0, rmtfs = 0;
    const bool metadataReady = PongLowDma::modemMetadataAddress(metadata);
    const bool rmtfsReady = PongLowDma::rmtfsAddress(rmtfs);
    if (!metadataReady || !rmtfsReady) {
        IOLog("THOR RMTFS V162: state=dma-unavailable metadata=%u rmtfs=%u\\n",
            unsigned(metadataReady), unsigned(rmtfsReady));
        return;
    }
    IOLog("THOR RMTFS V162: state=dma-admitted metadata=0x%llx rmtfs=0x%llx\\n",
        static_cast<unsigned long long>(metadata), static_cast<unsigned long long>(rmtfs));
    if (!pong_ufs_factory_nv) {
        IOLog("THOR RMTFS V162: state=ufs-unavailable\\n");
        return;
    }
    constexpr uint64_t MiB = 1024 * 1024;
    constexpr uint64_t expected[] = {8 * MiB, 8 * MiB, 8 * MiB, MiB};
    constexpr uint32_t blockBytes = 4096;
    auto *scratch = static_cast<uint8_t *>(IOMallocData(blockBytes));
    if (!scratch) {
        IOLog("THOR RMTFS V162: state=allocation-failed\\n");
        return;
    }

    unsigned complete = 0;
    for (unsigned slot = 0; slot < sizeof(expected) / sizeof(expected[0]); ++slot) {
        uint64_t bytes = 0;
        const int geometry = pong_ufs_factory_nv(slot, 0, nullptr, 0, &bytes);
        if (geometry || bytes != expected[slot]) {
            IOLog("THOR RMTFS V162: state=geometry-failed slot=%u status=%d bytes=%llu\\n",
                slot, geometry, static_cast<unsigned long long>(bytes));
            break;
        }

        const uint64_t offsets[] = {0, bytes - blockBytes};
        bool readable = true;
        for (const uint64_t offset : offsets) {
            uint64_t observed = 0;
            const int status = pong_ufs_factory_nv(slot, offset, scratch, blockBytes, &observed);
            bzero(scratch, blockBytes);
            if (status || observed != bytes) {
                IOLog("THOR RMTFS V162: state=read-failed slot=%u offset=%llu status=%d bytes=%llu\\n",
                    slot, static_cast<unsigned long long>(offset), status,
                    static_cast<unsigned long long>(observed));
                readable = false;
                break;
            }
        }
        if (!readable) {
            break;
        }
        ++complete;
        IOLog("THOR RMTFS V162: state=slot-verified slot=%u bytes=%llu sample_bytes=%u\\n",
            slot, static_cast<unsigned long long>(bytes), 2 * blockBytes);
    }
    IOFreeData(scratch, blockBytes);
    if (complete == sizeof(expected) / sizeof(expected[0])) {
        IOLog("THOR RMTFS V162: state=read-only-preflight-pass slots=%u\\n", complete);
    }
}

extern "C" void pong_rpmh_init(void) {''')
change('power', name, text)

for scope, changes in files.items():
    patch = []
    for name, (before, after) in changes.items():
        for kind, text in (('before', before), ('after', after)):
            target = stage / kind / scope / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
        patch.extend(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                         fromfile=f'a/{name}', tofile=f'b/{name}'))
    (stage / f'thor-v162-modem-{scope}.patch').write_text(''.join(patch))
