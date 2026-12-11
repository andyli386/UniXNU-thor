// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

#include "ModemFirmwareFat.h"
#include "ModemFirmwareGpt.h"
#include "ModemFirmwareMetadata.h"

struct ModemFirmwareProbe {
  unsigned slot;
  unsigned reads;
  uint64_t cachedBlock;
  uint8_t cache[kModemFirmwareBlockBytes];
  uint8_t fatScratch[kModemFirmwareBlockBytes];
  ThorModemFatMetadata metadata;
  uint8_t primary[kModemFirmwareEntryBytes];
};

static int modemFirmwareGptVerifyLocked(ModemFirmwareProbe &probe)
{
  const uint8_t tur[6] = {}, capacity[10] = {0x25};
  uint32_t scsi = 0;
  if (hostScsi(kModemFirmwareLun, tur, sizeof(tur), false, 0, 200000, &scsi) != kIOReturnSuccess ||
      hostScsi(kModemFirmwareLun, capacity, sizeof(capacity), true, 8, 200000, &scsi) != kIOReturnSuccess)
    return ENXIO;
  const auto *dma = gHost.virt + kDataOffset;
  if (loadBe32(dma) != kModemFirmwareLunBlocks - 1 || loadBe32(dma + 4) != kModemFirmwareBlockBytes)
    return ENXIO;
  gHost.modemFirmwareBlocks = kModemFirmwareLunBlocks;

  ModemFirmwareGptIdentity primary{}, backup{};
  if (hostRead4kLocked(kModemFirmwareLun, 1, 1) != kIOReturnSuccess ||
      !modemFirmwareGptHeader(dma, false, primary) ||
      hostRead4kLocked(kModemFirmwareLun, kModemFirmwareLunBlocks - 1, 1) != kIOReturnSuccess ||
      !modemFirmwareGptHeader(dma, true, backup) ||
      primary.tableCrc != backup.tableCrc ||
      memcmp(primary.diskGuid, backup.diskGuid, sizeof(primary.diskGuid)) ||
      hostRead4kLocked(kModemFirmwareLun, kModemFirmwarePrimaryEntries,
                       kModemFirmwareEntryBlocks) != kIOReturnSuccess ||
      !modemFirmwareGptEntries(dma, primary.tableCrc))
    return EIO;
  memcpy(probe.primary, dma, sizeof(probe.primary));
  if (hostRead4kLocked(kModemFirmwareLun, kModemFirmwareBackupEntries,
                       kModemFirmwareEntryBlocks) != kIOReturnSuccess ||
      memcmp(probe.primary, dma, sizeof(probe.primary)))
    return EIO;
  gHost.modemFirmwareGptVerified = true;
  return 0;
}

static bool modemFirmwareSlotRead(void *context, uint64_t offset, void *to, uint32_t bytes)
{
  auto &probe = *static_cast<ModemFirmwareProbe *>(context);
  if (!to || !bytes || bytes > kModemFirmwareBlockBytes ||
      offset > kModemFirmwareSlotBytes || bytes > kModemFirmwareSlotBytes - offset)
    return false;
  auto *out = static_cast<uint8_t *>(to);
  while (bytes) {
    const uint64_t lba = offset / kModemFirmwareBlockBytes + kModemFirmwareSlotStart[probe.slot];
    const uint32_t inside = offset % kModemFirmwareBlockBytes;
    uint32_t count = kModemFirmwareBlockBytes - inside;
    if (count > bytes)
      count = bytes;
    if (probe.cachedBlock != lba) {
      if (++probe.reads > 96 ||
          hostRead4k(kModemFirmwareLun, lba, 1, probe.cache) != kIOReturnSuccess)
        return false;
      probe.cachedBlock = lba;
    }
    memcpy(out, probe.cache + inside, count);
    out += count;
    offset += count;
    bytes -= count;
  }
  return true;
}

static void modemFirmwarePreflight()
{
  if (!__atomic_load_n(&gWifiUfsReady, __ATOMIC_ACQUIRE)) {
    IOLog("THOR MODEM FW V163: state=transport-not-ready\n");
    return;
  }
  auto *probe = static_cast<ModemFirmwareProbe *>(IOMallocData(sizeof(ModemFirmwareProbe)));
  if (!probe) {
    IOLog("THOR MODEM FW V163: state=allocation-failed\n");
    return;
  }

  IOLockLock(gHost.lock);
  int status = ENXIO;
  if (gHost.ready && !gHost.poisoned)
    status = modemFirmwareGptVerifyLocked(*probe);
  IOLockUnlock(gHost.lock);
  if (status) {
    IOLog("THOR MODEM FW V163: state=gpt-unavailable status=%d\n", status);
  } else {
    IOLog("THOR MODEM FW V163: state=gpt-verified lun=4 slots=2 selected=none\n");
    for (unsigned slot = 0; slot != 2; ++slot) {
      probe->slot = slot;
      probe->reads = 0;
      probe->cachedBlock = UINT64_MAX;
      const char *state = "fat-unavailable";
      if (thorModemReadFat(modemFirmwareSlotRead, probe, kModemFirmwareSlotBytes,
                           probe->metadata, probe->fatScratch)) {
        SHA256_CTX hash;
        uint8_t digest[sizeof(kThorModemMdtDigest)];
        SHA256_Init(&hash);
        SHA256_Update(&hash, probe->metadata.mdt, sizeof(probe->metadata.mdt));
        SHA256_Final(digest, &hash);
        if (memcmp(digest, kThorModemMdtDigest, sizeof(digest)))
          state = "mdt-digest-mismatch";
        else if (!thorModemMdtLayout(probe->metadata))
          state = "mdt-layout-mismatch";
        else
          state = "mdt-and-piece-sizes-verified";
      }
      IOLog("THOR MODEM FW V163: slot=%c state=%s block-reads=%u\n", 'a' + slot, state, probe->reads);
    }
  }

  IOLockLock(gHost.lock);
  gHost.modemFirmwareGptVerified = false;
  gHost.modemFirmwareBlocks = 0;
  IOLockUnlock(gHost.lock);
  bzero(probe, sizeof(*probe));
  IOFreeData(probe, sizeof(*probe));
}
