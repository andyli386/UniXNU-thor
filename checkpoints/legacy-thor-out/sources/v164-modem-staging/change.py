from pathlib import Path

def replace(path, old, new):
    f=Path(path)
    s=f.read_text()
    assert s.count(old)==1, (path, old)
    f.write_text(s.replace(old,new))

fat = 'ufs/ModemFirmwareFat.h'
replace(fat, "    uint32_t pieceBytes[32];\n", """    uint32_t pieceBytes[32];
    uint16_t pieceCluster[32];
""")
replace(fat, "                metadata.pieceBytes[index] = file.size;\n", """                metadata.pieceBytes[index] = file.size;
                metadata.pieceCluster[index] = file.cluster;
""")
replace(fat, """                                    ThorModemFatMetadata &metadata, uint8_t (&scratch)[4096])""", """                                    ThorModemFatMetadata &metadata, uint8_t (&scratch)[4096],
                                    ThorModemFat::Volume *opened = nullptr)""")
replace(fat, "    for (auto &size : metadata.pieceBytes) size = 0;\n", """    for (auto &size : metadata.pieceBytes) size = 0;
    for (auto &cluster : metadata.pieceCluster) cluster = 0;
""")
replace(fat, """    return read && imageBytes == ThorModemFat::imageSize && volume.open(scratch) &&
        ThorModemFat::imageDirectory(volume, scratch, directory) &&
        ThorModemFat::readDirectory(volume, directory, metadata, scratch, mdt) &&
        volume.readFile(mdt, metadata.mdt);""", """    if (!read || imageBytes != ThorModemFat::imageSize || !volume.open(scratch) ||
        !ThorModemFat::imageDirectory(volume, scratch, directory) ||
        !ThorModemFat::readDirectory(volume, directory, metadata, scratch, mdt) ||
        !volume.readFile(mdt, metadata.mdt))
        return false;
    if (opened) *opened = volume;
    return true;""")

meta = 'ufs/ModemFirmwareMetadata.h'
replace(meta, "// Pin the stock Thor metadata observed in both original slots. Validating\n// the directory lengths here does not validate any split payload contents.\n", """// Pin the stock Thor metadata observed in both original slots.
static constexpr unsigned kThorModemMdtPrefixBytes = 1076;
static constexpr unsigned kThorModemDigestTableOffset = kThorModemMdtPrefixBytes + 288;
static constexpr unsigned kThorModemDigestBytes = 48;
static constexpr unsigned kThorModemMdtHeaders = 32;

""")
replace(meta, "  constexpr unsigned headerCount = 32;\n", "  constexpr unsigned headerCount = kThorModemMdtHeaders;\n")
replace(meta, "  constexpr unsigned prefixBytes = 1076;\n", "  constexpr unsigned prefixBytes = kThorModemMdtPrefixBytes;\n")
replace(meta, """static bool thorModemMdtLayout""", """// Only use after validating the pinned MDT digest and the program headers.
static const uint8_t *thorModemSignedDigest(const ThorModemFatMetadata &metadata, unsigned index)
{
  static_assert(kThorModemDigestTableOffset +
      kThorModemMdtHeaders * kThorModemDigestBytes <= sizeof(metadata.mdt));
  return index < kThorModemMdtHeaders ?
      metadata.mdt + kThorModemDigestTableOffset + index * kThorModemDigestBytes : nullptr;
}

static bool thorModemMdtLayout""")
# Only sample externally stored loadable program segments. The piece
# directory may contain other names (including a copy of hash metadata).
with Path(meta).open('a') as f:
    f.write("""
static bool thorModemSmallPayload(const ThorModemFatMetadata &metadata, unsigned index,
                                  ThorModemFat::File &file)
{
  if (!index || index >= kThorModemMdtHeaders - 1 ||
      !(metadata.pieceMask & (1U << index)))
    return false;
  const auto *ph = metadata.mdt + 52 + index * 32;
  const uint32_t bytes = le32(ph + 16);
  if (le32(ph) != 1 || !bytes || bytes > ThorModemFat::blockSize ||
      bytes > le32(ph + 20) || metadata.pieceBytes[index] != bytes ||
      uint64_t(le32(ph + 4)) + bytes <= sizeof(metadata.mdt))
    return false;
  file = {metadata.pieceCluster[index], bytes};
  return true;
}
""")

access = 'ufs/ModemFirmwareAccess.h'
replace(access, "static void modemFirmwarePreflight()\n", """static bool modemFirmwareSha384Matches(const void *contents, unsigned bytes,
                                         const uint8_t *expected)
{
  static_assert(SHA384_DIGEST_LENGTH == kThorModemDigestBytes);
  SHA384_CTX hash;
  uint8_t digest[SHA384_DIGEST_LENGTH];
  SHA384_Init(&hash);
  SHA384_Update(&hash, contents, bytes);
  SHA384_Final(digest, &hash);
  return !memcmp(digest, expected, sizeof(digest));
}

static void modemFirmwarePayloadSamples(ModemFirmwareProbe &probe,
                                         const ThorModemFat::Volume &volume)
{
  constexpr unsigned sampleLimit = 4;
  const auto &metadata = probe.metadata;
  unsigned count = 0, bytes = 0, mask = 0;
  const char *state = "sample-verified";
  if (!modemFirmwareSha384Matches(metadata.mdt, kThorModemMdtPrefixBytes,
                                 thorModemSignedDigest(metadata, 0))) {
    state = "header-digest-mismatch";
  } else {
    for (unsigned i = 1; i < kThorModemMdtHeaders - 1 && count < sampleLimit; ++i) {
      ThorModemFat::File file{};
      if (!thorModemSmallPayload(metadata, i, file))
        continue;
      if (!volume.readFile(file, probe.fatScratch)) {
        state = "sample-read-failed";
        break;
      }
      if (!modemFirmwareSha384Matches(probe.fatScratch, file.size,
                                     thorModemSignedDigest(metadata, i))) {
        state = "sample-digest-mismatch";
        break;
      }
      ++count;
      bytes += file.size;
      mask |= 1U << i;
    }
    if (!count && !strcmp(state, "sample-verified"))
      state = "no-bounded-payload";
  }
  IOLog("THOR MODEM FW V164: slot=%c state=%s pieces=%u bytes=%u piece-mask=0x%08x block-reads=%u\\n",
        'a' + probe.slot, state, count, bytes, mask, probe.reads);
}

static void modemFirmwarePreflight()
""")
replace(access, """      const char *state = "fat-unavailable";
      if (thorModemReadFat(modemFirmwareSlotRead, probe, kModemFirmwareSlotBytes,
                           probe->metadata, probe->fatScratch)) {""", """      const char *state = "fat-unavailable";
      bool sample = false;
      ThorModemFat::Volume volume{};
      if (thorModemReadFat(modemFirmwareSlotRead, probe, kModemFirmwareSlotBytes,
                           probe->metadata, probe->fatScratch, &volume)) {""")
replace(access, """        else
          state = "mdt-and-piece-sizes-verified";
      }
      IOLog("THOR MODEM FW V163: slot=%c state=%s block-reads=%u\\n", 'a' + slot, state, probe->reads);""", """        else {
          state = "mdt-and-piece-sizes-verified";
          sample = true;
        }
      }
      IOLog("THOR MODEM FW V163: slot=%c state=%s block-reads=%u\\n", 'a' + slot, state, probe->reads);
      if (sample) modemFirmwarePayloadSamples(*probe, volume);""")
