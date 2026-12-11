from pathlib import Path
import difflib
import hashlib
import json
import shutil
import subprocess

out = Path('/__THOR_ARCHIVE__/THOR_OUT/v174-stream-staging')
reference = out.parent / 'v173-swipe-recovery/device/drivers/NativeUfs'
out.mkdir(exist_ok=True)
tree = out / 'ufs'
tree.mkdir(exist_ok=True)
for path in reference.iterdir():
    if path.is_file():
        shutil.copy2(path, tree / path.name)
old_patch = (out.parent / 'v166-modem-staging/thor-modem-stream-fat.patch').read_text()
fat_patch = old_patch.split('--- a/ModemFirmwareAccess.h')[0]
subprocess.run(['/usr/bin/patch', '-s', '-p1'], cwd=tree, input=fat_patch, text=True, check=True)

def edit(name, before, after):
    path = tree / name
    text = path.read_text()
    if text.count(before) != 1:
        raise SystemExit(f'Unexpected source in {name}: {before[:100]}')
    path.write_text(text.replace(before, after, 1))

edit('PongUfsTransport.cpp', '#include <kern/clock.h>\n', '#include <kern/clock.h>\n#include <kern/thread_call.h>\n')
edit('ModemFirmwareMetadata.h',
    'static bool thorModemSmallPayload(const ThorModemFatMetadata &metadata, unsigned index,\n',
    'static bool thorModemPayload(const ThorModemFatMetadata &metadata, unsigned index,\n')
edit('ModemFirmwareMetadata.h', ' || bytes > ThorModemFat::boundedFileBytes', '')
edit('ModemFirmwareMetadata.h', '  file = {metadata.pieceCluster[index], bytes};\n  return true;\n}\n',
    '''  file = {metadata.pieceCluster[index], bytes};
  return true;
}

static bool thorModemSmallPayload(const ThorModemFatMetadata &metadata, unsigned index,
                                  ThorModemFat::File &file)
{
  return thorModemPayload(metadata, index, file) && file.size <= ThorModemFat::boundedFileBytes;
}
''')
edit('ModemFirmwareAccess.h', '#include "ModemFirmwareMetadata.h"\n',
    '''#include "ModemFirmwareMetadata.h"

#if __has_include("ThorModemSlot.h")
#include "ThorModemSlot.h"
#endif
''')
edit('ModemFirmwareAccess.h', '  unsigned reads;\n', '''  unsigned reads;
  unsigned readBudget;
  uint64_t deadline;
''')
edit('ModemFirmwareAccess.h', '''  if (!to || !bytes || bytes > kModemFirmwareBlockBytes ||
''', '''  if ((probe.deadline && mach_absolute_time() >= probe.deadline) ||
      !to || !bytes || bytes > kModemFirmwareBlockBytes ||
''')
edit('ModemFirmwareAccess.h', '''      if (++probe.reads > 96 ||
          hostRead4k(kModemFirmwareLun, lba, 1, probe.cache) != kIOReturnSuccess)
''', '''      if (++probe.reads > probe.readBudget)
        return false;
      // Keep bulk verification cooperative and never sleep holding the UFS lock.
      if (probe.deadline && (probe.reads % 64) == 0)
        IOSleep(1);
      if (hostRead4k(kModemFirmwareLun, lba, 1, probe.cache) != kIOReturnSuccess)
''')
old = '''      const char *state = "fat-unavailable";
      bool sample = false;
      ThorModemFat::Volume volume{};
      if (thorModemReadFat(modemFirmwareSlotRead, probe, kModemFirmwareSlotBytes,
                           probe->metadata, probe->fatScratch, &volume)) {
        SHA256_CTX hash;
        uint8_t digest[sizeof(kThorModemMdtDigest)];
        SHA256_Init(&hash);
        SHA256_Update(&hash, probe->metadata.mdt, sizeof(probe->metadata.mdt));
        SHA256_Final(digest, &hash);
        if (memcmp(digest, kThorModemMdtDigest, sizeof(digest)))
          state = "mdt-digest-mismatch";
        else if (!thorModemMdtLayout(probe->metadata))
          state = "mdt-layout-mismatch";
        else {
          state = "mdt-and-piece-sizes-verified";
          sample = true;
        }
      }
      IOLog("THOR MODEM FW V163: slot=%c state=%s block-reads=%u\\n", 'a' + slot, state, probe->reads);
      if (sample) modemFirmwarePayloadSamples(*probe, volume);
'''
edit('ModemFirmwareAccess.h', old, '''      ThorModemFat::Volume volume{};
      const char *error = modemFirmwareOpen(*probe, volume);
      IOLog("THOR MODEM FW V163: slot=%c state=%s block-reads=%u\\n", 'a' + slot,
            error ? error : "mdt-and-piece-sizes-verified", probe->reads);
      if (!error)
        modemFirmwarePayloadSamples(*probe, volume);
''')
edit('ModemFirmwareAccess.h', 'static void modemFirmwarePreflight()\n', '''static const char *modemFirmwareOpen(ModemFirmwareProbe &probe, ThorModemFat::Volume &volume)
{
  if (!thorModemReadFat(modemFirmwareSlotRead, &probe, kModemFirmwareSlotBytes,
                       probe.metadata, probe.fatScratch, &volume))
    return "fat-unavailable";
  SHA256_CTX hash;
  uint8_t digest[sizeof(kThorModemMdtDigest)];
  SHA256_Init(&hash);
  SHA256_Update(&hash, probe.metadata.mdt, sizeof(probe.metadata.mdt));
  SHA256_Final(digest, &hash);
  if (memcmp(digest, kThorModemMdtDigest, sizeof(digest)))
    return "mdt-digest-mismatch";
  if (!thorModemMdtLayout(probe.metadata))
    return "mdt-layout-mismatch";
  return nullptr;
}

static int modemFirmwareAdmit(ModemFirmwareProbe &probe)
{
  IOLockLock(gHost.lock);
  int status = ENXIO;
  if (gHost.ready && !gHost.poisoned)
    status = modemFirmwareGptVerifyLocked(probe);
  IOLockUnlock(gHost.lock);
  return status;
}

static void modemFirmwareFinish(ModemFirmwareProbe *probe)
{
  IOLockLock(gHost.lock);
  gHost.modemFirmwareGptVerified = false;
  gHost.modemFirmwareBlocks = 0;
  IOLockUnlock(gHost.lock);
  bzero(probe, sizeof(*probe));
  IOFreeData(probe, sizeof(*probe));
}

#if defined(THOR_MODEM_PREFLIGHT_SLOT) && (THOR_MODEM_PREFLIGHT_SLOT == 0 || THOR_MODEM_PREFLIGHT_SLOT == 1)
static void modemFirmwareFullVerify(thread_call_param_t, thread_call_param_t call)
{
  (void)thread_call_free(static_cast<thread_call_t>(call));
  const unsigned slot = THOR_MODEM_PREFLIGHT_SLOT;
  auto *probe = static_cast<ModemFirmwareProbe *>(IOMallocData(sizeof(ModemFirmwareProbe)));
  if (!probe) {
    IOLog("THOR MODEM FW V174: slot=%c state=allocation-failed\\n", 'a' + slot);
    return;
  }
  probe->slot = slot;
  probe->reads = 0;
  // 109 MB payload plus FAT lookups, with a separate time bound.
  probe->readBudget = 100000;
  probe->cachedBlock = UINT64_MAX;
  clock_interval_to_deadline(90, NSEC_PER_SEC, &probe->deadline);
  const char *error = nullptr;
  unsigned pieces = 0, bytes = 0, mask = 0;
  ThorModemFat::Volume volume{};
  if (modemFirmwareAdmit(*probe))
    error = "gpt-unavailable";
  else
    error = modemFirmwareOpen(*probe, volume);
  if (!error && !modemFirmwareSha384Matches(probe->metadata.mdt, kThorModemMdtPrefixBytes,
                                            thorModemSignedDigest(probe->metadata, 0)))
    error = "header-digest-mismatch";
  for (unsigned i = 1; !error && i < kThorModemMdtHeaders - 1; ++i) {
    ThorModemFat::File file{};
    if (!thorModemPayload(probe->metadata, i, file))
      continue;
    SHA384_CTX hash;
    SHA384_Init(&hash);
    const auto hashChunk = [](void *context, const uint8_t *data, uint32_t size) {
      SHA384_Update(static_cast<SHA384_CTX *>(context), data, size);
      return true;
    };
    if (!volume.streamFile(file, probe->fatScratch, hashChunk, &hash)) {
      error = "segment-read-failed";
      break;
    }
    uint8_t digest[SHA384_DIGEST_LENGTH];
    SHA384_Final(digest, &hash);
    if (memcmp(digest, thorModemSignedDigest(probe->metadata, i), sizeof(digest))) {
      error = "segment-digest-mismatch";
      break;
    }
    ++pieces;
    bytes += file.size;
    mask |= 1U << i;
  }
  if (!error && (pieces != 27 || bytes != 109060028))
    error = "segment-coverage-mismatch";
  if (mach_absolute_time() >= probe->deadline)
    error = "deadline";
  else if (error && probe->reads > probe->readBudget)
    error = "read-budget";
  IOLog("THOR MODEM FW V174: slot=%c state=%s pieces=%u bytes=%u piece-mask=0x%08x block-reads=%u\\n",
        'a' + slot, error ? error : "all-segment-hashes-match", pieces, bytes, mask, probe->reads);
  modemFirmwareFinish(probe);
}
#endif

static void modemFirmwarePreflight()
''')
edit('ModemFirmwareAccess.h', '''  IOLockLock(gHost.lock);
  int status = ENXIO;
  if (gHost.ready && !gHost.poisoned)
    status = modemFirmwareGptVerifyLocked(*probe);
  IOLockUnlock(gHost.lock);
''', '''  static uint32_t attempted;
  if (__atomic_exchange_n(&attempted, 1, __ATOMIC_ACQ_REL)) {
    IOFreeData(probe, sizeof(*probe));
    return;
  }
  probe->readBudget = 96;
  probe->deadline = 0;
  const int status = modemFirmwareAdmit(*probe);
''')
old_end = '''  IOLockLock(gHost.lock);
  gHost.modemFirmwareGptVerified = false;
  gHost.modemFirmwareBlocks = 0;
  IOLockUnlock(gHost.lock);
  bzero(probe, sizeof(*probe));
  IOFreeData(probe, sizeof(*probe));
}
'''
path = tree / 'ModemFirmwareAccess.h'
s = path.read_text()
assert s.endswith(old_end)
path.write_text(s[:-len(old_end)] + '''  modemFirmwareFinish(probe);
#if defined(THOR_MODEM_PREFLIGHT_SLOT) && (THOR_MODEM_PREFLIGHT_SLOT == 0 || THOR_MODEM_PREFLIGHT_SLOT == 1)
  if (status)
    return;
  auto call = thread_call_allocate_with_options(modemFirmwareFullVerify, nullptr,
      THREAD_CALL_PRIORITY_LOW, THREAD_CALL_OPTIONS_ONCE);
  if (!call) {
    IOLog("THOR MODEM FW V174: state=worker-unavailable\\n");
    return;
  }
  uint64_t deadline = 0;
  clock_interval_to_deadline(30, NSEC_PER_SEC, &deadline);
  thread_call_enter1_delayed(call, call, deadline);
  IOLog("THOR MODEM FW V174: slot=%c state=scheduled\\n", 'a' + THOR_MODEM_PREFLIGHT_SLOT);
#endif
}
''')

files = ['ModemFirmwareFat.h', 'ModemFirmwareMetadata.h', 'ModemFirmwareAccess.h', 'PongUfsTransport.cpp']
patch = ''
for f in files:
    drop = 'drivers/NativeUfs/' + f
    patch += ''.join(difflib.unified_diff((reference/f).read_text().splitlines(keepends=True), (tree/f).read_text().splitlines(keepends=True), 'a/' + drop, 'b/' + drop))
out_patch = out / '0001-thor-verify-selected-slot-full-firmware.patch'
out_patch.write_text(patch)
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
(out / 'source-sha256.json').write_text(json.dumps({'patch': digest(out_patch), 'files': {'drivers/NativeUfs/' + f: {'before':digest(reference/f), 'after':digest(tree/f)} for f in files}}, indent=2)+'\n')
print(out_patch, digest(out_patch))
