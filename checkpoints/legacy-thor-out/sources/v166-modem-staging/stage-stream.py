from pathlib import Path
import difflib

out = Path(__file__).resolve().parent / 'ufs'
patches = []

def edit(name, old, new):
    path = out / name
    before = path.read_text()
    if before.count(old) != 1:
        raise SystemExit(f'Unexpected source in {name}')
    after = before.replace(old, new, 1)
    path.write_text(after)
    patches.extend(difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                       'a/' + name, 'b/' + name))

old = """    bool readFile(File file, uint8_t *data) const
    {
        if (!data || file.size > boundedFileBytes) return false;
        uint16_t seen[boundedFileBytes / 512];
        unsigned visited = 0;
        uint32_t remaining = file.size;
        uint16_t cluster = file.cluster;
        while (remaining) {
            if (!valid(cluster) || visited == sizeof(seen) / sizeof(seen[0])) return false;
            for (unsigned i = 0; i < visited; ++i) {
                if (seen[i] == cluster) return false;
            }
            seen[visited++] = cluster;
            const uint32_t bytesHere = remaining < clusterBytes ? remaining : clusterBytes;
            for (uint32_t offset = 0; offset < bytesHere;) {
                uint32_t chunk = bytesHere - offset;
                if (chunk > blockSize) chunk = blockSize;
                if (!fetch(clusterOffset(cluster) + offset, data, chunk)) return false;
                data += chunk;
                offset += chunk;
                remaining -= chunk;
            }
            if (!next(cluster, cluster)) return false;
        }
        return cluster >= 0xfff8;
    }
"""
new = """    bool readFile(File file, uint8_t *data) const
    {
        if (!data || file.size > boundedFileBytes) return false;
        return visitFile(file, [&](uint64_t offset, uint32_t size) {
            if (!fetch(offset, data, size)) return false;
            data += size;
            return true;
        });
    }

    using FileSink = bool (*)(void *, const uint8_t *, uint32_t);

    // Chunks are provisional until the entire immutable FAT chain and the
    // caller's digest have passed. The visitor may abort without reading ahead.
    bool streamFile(File file, uint8_t (&scratch)[blockSize],
                    FileSink sink, void *sinkContext) const
    {
        if (!sink) return false;
        return visitFile(file, [&](uint64_t offset, uint32_t size) {
            return fetch(offset, scratch, size) && sink(sinkContext, scratch, size);
        });
    }

private:
    template <typename Visitor>
    bool visitFile(File file, const Visitor &visit) const
    {
        if (!file.size) return file.cluster >= 0xfff8;
        if (!clusterBytes || file.size > bytes || (file.size - 1) / clusterBytes >= clusters)
            return false;
        uint32_t remaining = file.size;
        uint16_t cluster = file.cluster;
        while (remaining) {
            if (!valid(cluster)) return false;
            const uint32_t bytesHere = remaining < clusterBytes ? remaining : clusterBytes;
            for (uint32_t offset = 0; offset < bytesHere;) {
                uint32_t chunk = bytesHere - offset;
                if (chunk > blockSize) chunk = blockSize;
                if (!visit(clusterOffset(cluster) + offset, chunk)) return false;
                offset += chunk;
            }
            remaining -= bytesHere;
            if (!next(cluster, cluster)) return false;
        }
        // A repeated cluster in immutable FAT cannot reach EOC. This bounded
        // walk also rules out valid-looking short or overlong file chains.
        return cluster >= 0xfff8;
    }
"""
edit('ModemFirmwareFat.h', old, new)
old = """  // GPT mirror verification completes before this is reused for a small FAT payload.
  uint8_t transferScratch[kModemFirmwareEntryBytes];
"""
new = """  uint8_t transferScratch[kModemFirmwareEntryBytes];
"""
edit('ModemFirmwareAccess.h', old, new)
old = """  static_assert(ThorModemFat::boundedFileBytes <= sizeof(probe.transferScratch));
  constexpr unsigned sampleLimit = 4;
"""
new = """  constexpr unsigned sampleLimit = 4;
"""
edit('ModemFirmwareAccess.h', old, new)
old = """      if (!volume.readFile(file, probe.transferScratch)) {
        state = "sample-read-failed";
        break;
      }
      if (!modemFirmwareSha384Matches(probe.transferScratch, file.size,
                                     thorModemSignedDigest(metadata, i))) {
"""
new = """      SHA384_CTX streamHash;
      SHA384_Init(&streamHash);
      const auto hashChunk = [](void *context, const uint8_t *contents, uint32_t size) {
        SHA384_Update(static_cast<SHA384_CTX *>(context), contents, size);
        return true;
      };
      if (!volume.streamFile(file, probe.fatScratch, hashChunk, &streamHash)) {
        state = "sample-read-failed";
        break;
      }
      uint8_t digest[SHA384_DIGEST_LENGTH];
      SHA384_Final(digest, &streamHash);
      if (memcmp(digest, thorModemSignedDigest(metadata, i), sizeof(digest))) {
"""
edit('ModemFirmwareAccess.h', old, new)
candidate = [out / name for name in ('ModemFirmwareFat.h', 'ModemFirmwareAccess.h')]
source = out.parents[1] / 'v165-graphics-cellular/device/drivers/NativeUfs'
result = []
for path in candidate:
    name = path.name
    result.extend(difflib.unified_diff((source / name).read_text().splitlines(keepends=True),
        path.read_text().splitlines(keepends=True), 'a/' + name, 'b/' + name))
(out.parent / 'thor-modem-stream-fat.patch').write_text(''.join(result))
