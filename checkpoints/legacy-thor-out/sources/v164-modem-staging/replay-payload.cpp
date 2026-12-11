#include <CommonCrypto/CommonDigest.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include "ufs/ModemFirmwareFat.h"
static uint32_t le32(const uint8_t *p) { return ThorModemFat::read32(p); }
#include "ufs/ModemFirmwareMetadata.h"
#define SHA384_CTX CC_SHA512_CTX
#define SHA384_DIGEST_LENGTH CC_SHA384_DIGEST_LENGTH
#define SHA384_Init CC_SHA384_Init
#define SHA384_Update CC_SHA384_Update
#define SHA384_Final CC_SHA384_Final

static char receipt[256]{};

static void IOLog(const char *format, ...)
{
    va_list args;
    va_start(args, format);
    vsnprintf(receipt, sizeof(receipt), format, args);
    va_end(args);
}

struct ModemFirmwareProbe {
    unsigned slot;
    unsigned reads;
    ThorModemFatMetadata metadata;
    uint8_t transferScratch[12288];
};

static bool modemFirmwareSha384Matches(const void *contents, unsigned bytes,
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
  static_assert(ThorModemFat::boundedFileBytes <= sizeof(probe.transferScratch));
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
      if (!volume.readFile(file, probe.transferScratch)) {
        state = "sample-read-failed";
        break;
      }
      if (!modemFirmwareSha384Matches(probe.transferScratch, file.size,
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
  IOLog("THOR MODEM FW V164: slot=%c state=%s pieces=%u bytes=%u piece-mask=0x%08x block-reads=%u\n",
        'a' + probe.slot, state, count, bytes, mask, probe.reads);
}


extern "C" const char *replayPayload(ThorModemFatRead read, void *arg, unsigned slot,
                                     uint64_t *firstPayloadOffset)
{
    ModemFirmwareProbe probe{};
    uint8_t fatScratch[4096];
    ThorModemFat::Volume volume{};
    probe.slot = slot;
    if (!thorModemReadFat(read, arg, ThorModemFat::imageSize, probe.metadata, fatScratch, &volume))
        return "failed FAT preflight";
    uint8_t sha[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(probe.metadata.mdt, sizeof(probe.metadata.mdt), sha);
    if (memcmp(sha,kThorModemMdtDigest,sizeof(sha)) || !thorModemMdtLayout(probe.metadata))
        return "failed pinned MDT preflight";

    const auto &metadata = probe.metadata;
    for (unsigned i = 1; i < kThorModemMdtHeaders - 1; ++i) {
        ThorModemFat::File file{};
        if (thorModemSmallPayload(metadata, i, file)) {
            *firstPayloadOffset = volume.clusterOffset(file.cluster);
            break;
        }
    }
    modemFirmwarePayloadSamples(probe, volume);
    return receipt;
}
