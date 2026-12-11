from pathlib import Path
root=Path(__file__).resolve().parent/'device/drivers/NativeUfs'
p=root/'ModemFirmwareFat.h'; s=p.read_text()
s=s.replace('return visitFile(file, [&](uint64_t offset, uint32_t size)', 'return visitFile(file, blockSize, [&](uint64_t offset, uint32_t size)',1)
s=s.replace('    bool streamFile(File file, uint8_t (&scratch)[blockSize],','    template <size_t capacity>\n    bool streamFile(File file, uint8_t (&scratch)[capacity],')
s=s.replace('        if (!sink) return false;\n        return visitFile(file, [&](uint64_t offset, uint32_t size) {\n            return fetch(offset, scratch, size) && sink(sinkContext, scratch, size);','''        static_assert(capacity >= blockSize && capacity <= 32768);
        if (!sink) return false;
        return visitFile(file, capacity, [&](uint64_t offset, uint32_t size) {
            return offset < bytes && size <= bytes - offset && read(context, offset, scratch, size) &&
                sink(sinkContext, scratch, size);''')
s=s.replace('bool visitFile(File file, const Visitor &visit)', 'bool visitFile(File file, uint32_t maxChunk, const Visitor &visit)').replace('if (chunk > blockSize) chunk = blockSize;', 'if (chunk > maxChunk) chunk = maxChunk;', 1)
p.write_text(s)
p=root/'ModemFirmwareAccess.h';s=p.read_text()
s=s.replace('  uint64_t cachedBlock;\n  uint8_t cache[kModemFirmwareBlockBytes];','''  unsigned commands, nextCache;
  uint64_t cachedBlock[2];
  // Small reads alternate between the primary and mirror FAT during the walk.
  uint8_t cache[2][kModemFirmwareBlockBytes];''')
s=s.replace('  // GPT mirror verification completes before this is reused for a small FAT payload.\n  uint8_t transferScratch[kModemFirmwareEntryBytes];','''  // The GPT table and streamed FAT clusters reuse the same scratch allocation.
  uint8_t transferScratch[4 * kModemFirmwareBlockBytes];''')
s=s.replace('  memcpy(probe.transferScratch, dma, sizeof(probe.transferScratch));','''  static_assert(kModemFirmwareEntryBytes <= sizeof(probe.transferScratch));
  static_assert(sizeof(probe.transferScratch) <= kDataMax);
  memcpy(probe.transferScratch, dma, kModemFirmwareEntryBytes);''').replace('memcmp(probe.transferScratch, dma, sizeof(probe.transferScratch))','memcmp(probe.transferScratch, dma, kModemFirmwareEntryBytes)')
i=s.index('static bool modemFirmwareSlotRead');j=s.index('static bool modemFirmwareSha384Matches',i)
s=s[:i]+'''static void modemFirmwareResetReads(ModemFirmwareProbe &probe)
{
  probe.reads = probe.commands = probe.nextCache = 0;
  probe.cachedBlock[0] = probe.cachedBlock[1] = UINT64_MAX;
}

static bool modemFirmwareReadBlocks(ModemFirmwareProbe &probe, uint64_t lba,
                                     unsigned blocks, void *out)
{
  const unsigned before = probe.reads;
  probe.reads += blocks;
  if (probe.reads > probe.readBudget)
    return false;
  // Yield once per 256 KiB, with the shared root-storage lock released.
  if (probe.deadline && before / 64 != probe.reads / 64)
    IOSleep(1);
  if (probe.deadline && mach_absolute_time() >= probe.deadline)
    return false;
  ++probe.commands;
  return hostRead4k(kModemFirmwareLun, lba, blocks, out) == kIOReturnSuccess;
}

static bool modemFirmwareSlotRead(void *context, uint64_t offset, void *to, uint32_t bytes)
{
  auto &probe = *static_cast<ModemFirmwareProbe *>(context);
  if ((probe.deadline && mach_absolute_time() >= probe.deadline) ||
      !to || !bytes || bytes > sizeof(probe.transferScratch) ||
      offset > kModemFirmwareSlotBytes || bytes > kModemFirmwareSlotBytes - offset)
    return false;
  auto *out = static_cast<uint8_t *>(to);
  while (bytes) {
    const uint64_t lba = offset / kModemFirmwareBlockBytes + kModemFirmwareSlotStart[probe.slot];
    const unsigned inside = offset % kModemFirmwareBlockBytes;
    unsigned count;
    if (!inside && bytes >= kModemFirmwareBlockBytes) {
      const unsigned blocks = bytes / kModemFirmwareBlockBytes;
      if (!modemFirmwareReadBlocks(probe, lba, blocks, out))
        return false;
      count = blocks * kModemFirmwareBlockBytes;
    } else {
      unsigned line = 0;
      if (probe.cachedBlock[0] != lba) {
        line = 1;
        if (probe.cachedBlock[1] != lba) {
          line = probe.nextCache;
          probe.nextCache ^= 1U;
          probe.cachedBlock[line] = UINT64_MAX;
          if (!modemFirmwareReadBlocks(probe, lba, 1, probe.cache[line]))
            return false;
          probe.cachedBlock[line] = lba;
        }
      }
      count = kModemFirmwareBlockBytes - inside;
      if (count > bytes) count = bytes;
      memcpy(out, probe.cache[line] + inside, count);
    }
    out += count;
    offset += count;
    bytes -= count;
  }
  return true;
}

'''+s[j:]
s=s.replace('  probe.reads = 0;\n  // 109 MB','  modemFirmwareResetReads(probe);\n  // 109 MB').replace('  probe.cachedBlock = UINT64_MAX;\n','').replace('      probe->reads = 0;\n      probe->cachedBlock = UINT64_MAX;','      modemFirmwareResetReads(*probe);')
s=s.replace('volume.streamFile(file, probe.fatScratch, chunk, &transfer)', 'volume.streamFile(file, probe.transferScratch, chunk, &transfer)')
a='  // modemFirmwareOpen verifies the pinned MDT'
s=s.replace(a,'''  if (!error && write)
    IOLog("THOR MODEM FW V220: stage=begin slot=%c max-read=%zu\\n",
          'a' + slot, sizeof(probe.transferScratch));
  uint64_t nextProgress = 64ULL * 1024 * 1024;
'''+a)
a='    counts.zeroBytes += zeroBytes;'
s=s.replace(a,a+'''
    const uint64_t staged = counts.bytes + counts.zeroBytes;
    if (write && staged >= nextProgress) {
      IOLog("THOR MODEM FW V220: stage=progress load=%u file=%u zero=%llu commands=%u blocks=%u\\n",
            counts.loads, counts.bytes, static_cast<unsigned long long>(counts.zeroBytes),
            probe.commands, probe.reads);
      nextProgress = ((staged >> 26) + 1) << 26;
    }''')
p.write_text(s)
