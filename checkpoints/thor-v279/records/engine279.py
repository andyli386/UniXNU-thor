#!/usr/bin/env python3
"""engine279.py <ThorMssServe.inc>: the modem's file service serves /readonly/firmware/ from the modem's firmware volume
(exact anchors; a second run refuses).

Why: two sessions on v273 and v277 show the modem writing /readwrite/server_check.txt and then asking for its configuration
files under /readonly/firmware/image/modem_pr/mcfg/...; until they are served its radio software does not start and DMS stays
OFFLINE.  The K90 port documents the same requests and the fixes that make the modem come online (its docs/progress/
2026-11-20-modem-tftp.md): the service maps /readonly/firmware/ to the firmware volume's root, keeps whole files in memory,
and never moves a block when the GLINK intent refuses a send.  This engine keeps its send-delayed behaviour as it was and adds
the volume: the files are read by path through thor_modem_file_read (drivers/NativeUfs/ThorModemFiles.h) into a small cache
(four files, 4 MiB each, 8 MiB in all), evicted by first use."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'kTftpFirmwareSlots' not in s, 'in place'


def edit(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:70])
    s = s.replace(old, new)


# the files of the firmware volume, and the read at run time
edit('''constexpr unsigned kTftpFiles = 8, kTftpFileMost = 64 * 1024;
''', '''constexpr unsigned kTftpFiles = 8, kTftpFileMost = 64 * 1024;
/* v279: the files of the modem's firmware volume (/readonly/firmware/...), kept whole, four of them, 4 MiB each, 8 MiB in all */
constexpr unsigned kTftpFirmwareSlots = 4, kTftpFirmwareMost = 4 * 1024 * 1024, kTftpFirmwareHeld = 8 * 1024 * 1024;
extern "C" int thor_modem_file_size(const char *path, uint64_t *bytes);
extern "C" int thor_modem_file_read(const char *path, uint64_t offset, void *dst, uint32_t *bytes);
''')
edit('''struct TftpFile { bool used; char name[kTftpPath]; uint8_t *data; uint32_t bytes, allocated; };
''', '''struct TftpFile { bool used; char name[kTftpPath]; uint8_t *data; uint32_t bytes, allocated; uint64_t used_at; };
''')
edit('''TftpTransfer gTftp[kTftpSessions];
TftpFile gTftpFiles[kTftpFiles];
''', '''TftpTransfer gTftp[kTftpSessions];
TftpFile gTftpFiles[kTftpFiles];
TftpFile gTftpVolume[kTftpFirmwareSlots];        /* v279: whole files of the modem's firmware volume */
uint32_t gTftpVolumeHeld;
unsigned gTftpVolumeLines, gTftpVolumeFiles;
''')
edit('''    bool used, write, pending, retiring, done, terminal, oack, error;
''', '''    bool used, write, pending, retiring, done, terminal, oack, error;
    bool firmware;                         /* v279: its file is one of the firmware volume's, not of the store */
''')

# the path: /readonly/firmware/... now names a file of the volume (2), its subpath in out
edit('''    const char *rest = nullptr;
    if (!strncmp(in, "/readwrite/", 11)) rest = in + 11;
    else if (!strncmp(in, "readwrite/", 10)) rest = in + 10;
    else {
        for (const char *prefix : firmware) {
            const unsigned bytes = unsigned(strlen(prefix));
            if (!strncmp(in, prefix, bytes) || !strncmp(in, prefix + 1, bytes - 1)) return 0;
        }
        return -1;
    }
    unsigned n = 0;
    for (; rest[n]; ++n) {
        const char c = rest[n];
        const bool plain = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_';
        if (!plain || n + 1 >= cap) return -1;     /* the store has no directories, and no name may climb out of it */
        out[n] = c;
    }
    out[n] = 0;
    if (n <= 2 && out[0] == '.' && (n == 1 || out[1] == '.')) return -1;   /* "." and ".." */
    return n ? 1 : -1;
}''', '''    const char *rest = nullptr;
    bool volume = false;
    if (!strncmp(in, "/readwrite/", 11)) rest = in + 11;
    else if (!strncmp(in, "readwrite/", 10)) rest = in + 10;
    else {
        for (const char *prefix : firmware) {
            const unsigned bytes = unsigned(strlen(prefix));
            if (!strncmp(in, prefix, bytes)) { rest = in + bytes; volume = true; break; }
            if (!strncmp(in, prefix + 1, bytes - 1)) { rest = in + bytes - 1; volume = true; break; }
        }
        if (!rest) return -1;
    }
    unsigned n = 0;
    /* every prefix names a place under the firmware volume's image directory: what follows "image/" is the path there */
    if (volume && strncmp(rest, "image/", 6)) {
        const char image[] = "image/";
        if (sizeof image - 1 >= cap) return -1;
        memcpy(out, image, sizeof image - 1);
        n = sizeof image - 1;
    }
    bool dot = false;                      /* a segment that is "." or ".." */
    for (; rest[n]; ++n) {
        const char c = rest[n];
        const bool plain = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.' || c == '-' || c == '_';
        if ((!plain && !(volume && c == '/')) || n + 1 >= cap) return -1;
        if (c == '/') {                    /* the volume's paths have directories; none may be empty or climb out */
            if (!n || rest[n - 1] == '/' || rest[n - 1] == '.') return -1;
            dot = false;
        }
        if (c == '.') dot = true;
        out[n] = c;
    }
    out[n] = 0;
    if (!n || out[n - 1] == '/' || out[n - 1] == '.') return -1;
    (void)dot;
    return volume ? 2 : 1;
}''')

# the firmware files: found by name, read whole, evicted by first use
edit('''static int tftpFind(const char *name)
''', '''/* v279: a whole file of the modem's firmware volume, read through the storage driver; -1 when it cannot be had. */
static int tftpVolumeOpen(const char *name)
{
    for (unsigned i = 0; i < kTftpFirmwareSlots; ++i) {
        if (gTftpVolume[i].used && !strcmp(gTftpVolume[i].name, name)) {
            gTftpVolume[i].used_at = tftpNow();
            return int(i);
        }
    }
    uint64_t bytes = 0;
    if (thor_modem_file_size(name, &bytes) || !bytes || bytes > kTftpFirmwareMost) return -1;
    unsigned slot = kTftpFirmwareSlots;
    for (unsigned i = 0; i < kTftpFirmwareSlots && slot == kTftpFirmwareSlots; ++i) {
        if (!gTftpVolume[i].used) slot = i;
    }
    while (slot == kTftpFirmwareSlots) {    /* the file used longest ago gives way */
        unsigned oldest = 0;
        for (unsigned i = 1; i < kTftpFirmwareSlots; ++i) {
            if (gTftpVolume[i].used_at < gTftpVolume[oldest].used_at) oldest = i;
        }
        if (gTftpVolume[oldest].data) IOFreeData(gTftpVolume[oldest].data, gTftpVolume[oldest].allocated);
        gTftpVolumeHeld -= gTftpVolume[oldest].allocated;
        bzero(&gTftpVolume[oldest], sizeof gTftpVolume[oldest]);
        slot = oldest;
    }
    if (gTftpVolumeHeld + bytes > kTftpFirmwareHeld) return -1;
    uint8_t *data = static_cast<uint8_t *>(IOMallocData(size_t(bytes)));
    if (!data) return -1;
    uint64_t at = 0;
    while (at < bytes) {
        uint32_t want = unsigned(bytes - at < 32768 ? bytes - at : 32768);
        const int error = thor_modem_file_read(name, at, data + at, &want);
        if (error || !want) { IOFreeData(data, size_t(bytes)); return -1; }
        at += want;
    }
    TftpFile &file = gTftpVolume[slot];
    bzero(&file, sizeof file);
    file.used = true;
    (void)snprintf(file.name, sizeof file.name, "%s", name);
    file.data = data;
    file.bytes = uint32_t(bytes);
    file.allocated = uint32_t(bytes);
    file.used_at = tftpNow();
    gTftpVolumeHeld += uint32_t(bytes);
    ++gTftpVolumeFiles;
    if (gTftpVolumeLines < 24) {
        ++gTftpVolumeLines;
        IOLog("THOR SERVE V279: the modem's file %s is served from its firmware volume (%u KiB)\\n", name, unsigned(bytes >> 10));
    }
    return int(slot);
}

static int tftpFind(const char *name)
''')

# opening: the store, or the volume
edit('''static int tftpOpen(TftpTransfer &t, uint64_t declared)
{
    if (t.write && declared && declared > kTftpFileMost) return kErrTooBig;   /* before anything is made for it */
''', '''static int tftpOpen(TftpTransfer &t, uint64_t declared)
{
    if (t.firmware) {                      /* v279: a read of the firmware volume's files; they are not written */
        if (t.write) return kErrNoEntry;
        const int at = tftpVolumeOpen(t.name);
        if (at < 0) return kErrNoEntry;
        t.file = at;
        t.remaining = gTftpVolume[at].bytes;
        return 0;
    }
    if (t.write && declared && declared > kTftpFileMost) return kErrTooBig;   /* before anything is made for it */
''')

# the data and the place in it: the store's file or the volume's
edit('''static void tftpData(TftpTransfer &t)
{
    const TftpFile &f = gTftpFiles[t.file];
''', '''static void tftpData(TftpTransfer &t)
{
    const TftpFile &f = t.firmware ? gTftpVolume[t.file] : gTftpFiles[t.file];
''')

# the request: the firmware prefixes are volume paths now
edit('''    char name[kTftpPath];
    const int kind = tftpPath(asked, name, sizeof name);
    if (kind == 0) {
        ++gTftpFirmware;
        tftpRefuse(t, t.write ? 2 : 1, t.write ? "a write under the directories of the firmware, which are not served" : "a file of the firmware: none is served yet");
        return;
    }
    if (kind < 0) { tftpRefuse(t, 2, "a name outside the store"); return; }
''', '''    char name[kTftpPath];
    const int kind = tftpPath(asked, name, sizeof name);
    if (kind < 0) { tftpRefuse(t, 2, "a name outside the store"); return; }
    t.firmware = kind == 2;
    if (t.firmware && t.write) {
        ++gTftpFirmware;
        tftpRefuse(t, 2, "a write under the directories of the firmware, which are not written");
        return;
    }
''')
edit('''    if (gTftpLines < kTftpLines) {
        ++gTftpLines;
        IOLog("THOR SERVE V274: tftp request %u: a %s of /readwrite/%s from %u:%#x (%u bytes of request; options %#x; block %u)\\n",
              gTftpRequests, t.write ? "write" : "read", t.name, srcNode, srcPort, n, options, t.block);
    }
    const int error = tftpOpen(t, declared);
    if (error) {
        tftpRefuse(t, error == kErrNoEntry ? 1 : error == kErrTooBig ? 3 : 2,
                   error == kErrNoEntry ? "no such file" : error == kErrTooBig ? "more than a file of the store holds" : "the store has no room");
        return;
    }
''', '''    if (gTftpLines < kTftpLines) {
        ++gTftpLines;
        IOLog("THOR SERVE V274: tftp request %u: a %s of %s%s from %u:%#x (%u bytes of request; options %#x; block %u)\\n",
              gTftpRequests, t.write ? "write" : "read", t.firmware ? "/readonly/firmware/" : "/readwrite/", t.name, srcNode, srcPort, n, options, t.block);
    }
    const int error = tftpOpen(t, declared);
    if (error) {
        if (t.firmware) ++gTftpFirmware;
        tftpRefuse(t, error == kErrNoEntry ? 1 : error == kErrTooBig ? 3 : 2,
                   error == kErrNoEntry ? (t.firmware ? "not in the modem's firmware volume" : "no such file") :
                   error == kErrTooBig ? "more than a file of the store holds" : "the store has no room");
        return;
    }
''')

# the report and the teardown count the volume's files
edit('''    gTftpReported[1] = gTftpReadBytes + gTftpWriteBytes;
''', '''    gTftpReported[1] = gTftpReadBytes + gTftpWriteBytes + gTftpVolumeHeld;
''')
edit('''static void tftpTeardown()
''', '''static void tftpTeardown()
{
    for (auto &file : gTftpVolume) {
        if (file.data) IOFreeData(file.data, file.allocated);
        bzero(&file, sizeof file);
    }
    gTftpVolumeHeld = 0;
''')
p.write_text(s)
print('engine: the firmware volume is served')
