#include "ModemFirmwareFat.h"

#include <cassert>
#include <cstring>
#include <iostream>
#include <vector>

namespace {
constexpr uint32_t sector = 512;
constexpr uint32_t clusterSize = 16 * sector;
constexpr uint32_t fatLength = 192 * sector;
constexpr uint32_t rootOffset = sector + 2 * fatLength;
constexpr uint32_t dataOffset = rootOffset + 512 * 32;

void put16(uint8_t *p, uint16_t value)
{
    p[0] = value;
    p[1] = value >> 8;
}

void put32(uint8_t *p, uint32_t value)
{
    put16(p, value);
    put16(p + 2, value >> 16);
}

void entry(uint8_t *p, const char *name, uint8_t attrs, uint16_t start, uint32_t size)
{
    std::memcpy(p, name, 11);
    p[11] = attrs;
    put16(p + 26, start);
    put32(p + 28, size);
}

struct Fixture {
    std::vector<uint8_t> storage = std::vector<uint8_t>(1024 * 1024);
    uint32_t calls = 0;

    Fixture()
    {
        auto *boot = storage.data();
        put16(boot + 11, sector);
        boot[13] = clusterSize / sector;
        put16(boot + 14, 1);
        boot[16] = 2;
        put16(boot + 17, 512);
        put16(boot + 22, fatLength / sector);
        put32(boot + 32, ThorModemFat::imageSize / sector);
        std::memcpy(boot + 54, "FAT16   ", 8);
        put16(boot + 510, 0xaa55);
        fat(2, 0xffff);
        fat(3, 0xffff);
        entry(boot + rootOffset, "IMAGE      ", 0x10, 2, 0);
        entry(boot + dataOffset, "MODEM   MDT", 0x20, 3, 5884);
        entry(boot + dataOffset + 32, "MODEM   B01", 0x20, 4, 7118);
        entry(boot + dataOffset + 64, "MODEM   B31", 0x20, 5, 4808);
        std::memset(boot + dataOffset + clusterSize, 0xa9, 5884);
    }

    void fat(uint16_t cluster, uint16_t next)
    {
        put16(storage.data() + sector + 2 * cluster, next);
        put16(storage.data() + sector + fatLength + 2 * cluster, next);
    }

    static bool read(void *context, uint64_t offset, void *dst, uint32_t size)
    {
        auto *fixture = static_cast<Fixture *>(context);
        assert(size && size <= 4096);
        assert(offset <= ThorModemFat::imageSize && size <= ThorModemFat::imageSize - offset);
        ++fixture->calls;
        if (offset > fixture->storage.size() || size > fixture->storage.size() - offset) return false;
        std::memcpy(dst, fixture->storage.data() + offset, size);
        return true;
    }

    bool inspect(ThorModemFatMetadata &metadata, uint64_t imageSize = ThorModemFat::imageSize)
    {
        uint8_t scratch[4096];
        return thorModemReadFat(read, this, imageSize, metadata, scratch);
    }
};
} // namespace

int main()
{
    ThorModemFatMetadata metadata{};
    Fixture normal;
    assert(normal.inspect(metadata));
    assert(metadata.pieceMask == ((1u << 1) | (1u << 31)));
    assert(metadata.pieceBytes[1] == 7118 && metadata.pieceBytes[31] == 4808);
    for (const uint8_t byte : metadata.mdt) assert(byte == 0xa9);
    assert(normal.calls <= 16);

    Fixture wrongSize;
    assert(!wrongSize.inspect(metadata, ThorModemFat::imageSize - 4096) && wrongSize.calls == 0);

    Fixture badBpb;
    put32(badBpb.storage.data() + 32, ThorModemFat::imageSize / sector + 1);
    assert(!badBpb.inspect(metadata) && badBpb.calls == 1);

    Fixture duplicateRoot;
    entry(duplicateRoot.storage.data() + rootOffset + 32, "IMAGE      ", 0x10, 5, 0);
    assert(!duplicateRoot.inspect(metadata));

    Fixture duplicateMdt;
    entry(duplicateMdt.storage.data() + dataOffset + 96, "MODEM   MDT", 0x20, 5, 5884);
    assert(!duplicateMdt.inspect(metadata));

    Fixture duplicatePiece;
    entry(duplicatePiece.storage.data() + dataOffset + 96, "MODEM   B01", 0x20, 5, 7118);
    assert(!duplicatePiece.inspect(metadata));

    Fixture invalidPiece;
    entry(invalidPiece.storage.data() + dataOffset + 96, "MODEM   B32", 0x20, 5, 7118);
    assert(!invalidPiece.inspect(metadata));

    Fixture directoryCycle;
    directoryCycle.fat(2, 2);
    assert(!directoryCycle.inspect(metadata) && directoryCycle.calls <= 40);

    Fixture mdtCycle;
    mdtCycle.fat(3, 3);
    assert(!mdtCycle.inspect(metadata));

    Fixture badMirror;
    put16(badMirror.storage.data() + sector + fatLength + 2 * 3, 4);
    assert(!badMirror.inspect(metadata));

    Fixture missingData;
    missingData.storage.resize(dataOffset + clusterSize);
    assert(!missingData.inspect(metadata));

    Fixture fragment;
    ThorModemFat::Volume volume{};
    uint8_t scratch[ThorModemFat::blockSize];
    assert(thorModemReadFat(Fixture::read, &fragment, ThorModemFat::imageSize,
                          metadata, scratch, &volume));
    constexpr uint16_t chain[] = {8, 16, 12, 25, 19, 27, 22, 32, 45};
    constexpr uint32_t fileBytes = 8 * clusterSize + 63;
    for (unsigned i = 0; i < sizeof(chain) / sizeof(*chain); ++i) {
        auto *at = fragment.storage.data() + dataOffset + (chain[i] - 2) * clusterSize;
        for (unsigned j = 0; j < clusterSize; ++j)
            at[j] = (i * 747u + j * 113u) % 251;
        fragment.fat(chain[i], i + 1 < sizeof(chain) / sizeof(*chain) ? chain[i + 1] : 0xffff);
    }

    struct TrackingSink {
        unsigned bytes = 0, chunks = 0;
        bool refuse = false;
    } result;
    const auto track = [](void *context, const uint8_t *contents, uint32_t bytes) {
        auto &sink = *static_cast<TrackingSink *>(context);
        assert(bytes && bytes <= 4096 && sink.bytes + bytes <= fileBytes);
        for (unsigned i = 0; i < bytes; ++i) {
            const unsigned offset = sink.bytes + i;
            if (contents[i] != ((offset / clusterSize) * 747u + (offset % clusterSize) * 113u) % 251)
                return false;
        }
        sink.bytes += bytes;
        ++sink.chunks;
        return !sink.refuse;
    };
    ThorModemFat::File file{chain[0], fileBytes};
    assert(volume.streamFile(file, scratch, track, &result));
    assert(result.bytes == fileBytes && result.chunks == 17);
    auto calls = fragment.calls;
    assert(!volume.readFile(file, scratch) && fragment.calls == calls);
    assert(!volume.streamFile(file, scratch, nullptr, &result) && fragment.calls == calls);

    result = {0, 0, true};
    assert(!volume.streamFile(file, scratch, track, &result));
    assert(result.bytes == sizeof(scratch) && fragment.calls == calls + 1);

    auto fileCopy = file;
    fileCopy.size = static_cast<uint32_t>(ThorModemFat::imageSize + 1);
    calls = fragment.calls;
    assert(!volume.streamFile(fileCopy, scratch, track, &result) && fragment.calls == calls);

    result = {};
    fragment.fat(chain[0], 0xffff);
    assert(!volume.streamFile(file, scratch, track, &result) && result.bytes == clusterSize);

    const auto countOnly = [](void *context, const uint8_t *, uint32_t bytes) {
        *static_cast<uint32_t *>(context) += bytes;
        return true;
    };
    uint32_t count = 0;
    fragment.fat(chain[0], chain[1]);
    fragment.fat(chain[1], chain[0]);
    calls = fragment.calls;
    assert(!volume.streamFile(file, scratch, countOnly, &count));
    assert(count == fileBytes && fragment.calls == calls + 17 + 2 * 9);

    fragment.fat(chain[1], chain[2]);
    fragment.fat(chain[8], 0xfff7);
    count = 0;
    assert(!volume.streamFile(file, scratch, countOnly, &count));

    fragment.fat(chain[8], chain[0]);
    count = 0;
    assert(!volume.streamFile(file, scratch, countOnly, &count));

    fragment.fat(chain[8], 0xffff);
    put16(fragment.storage.data() + sector + fatLength + 2 * chain[3], chain[5]);
    count = 0;
    assert(!volume.streamFile(file, scratch, countOnly, &count));

    std::cout << "PASS large fragmented firmware stream, exact EOF, duplicate cycle, FAT mirror, sink abort and bounds\n";
    std::cout << "PASS FAT16 metadata, directory shape, read budget, incorrect capacity, duplicate/cycle/bounds cases\n";
}
