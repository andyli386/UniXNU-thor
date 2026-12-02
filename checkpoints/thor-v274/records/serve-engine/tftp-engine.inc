/* ---- v274: the file service of the modem (TFTP over QRTR) ------------------------------------------ */
/* The wire protocol is TFTP's (RFC 1350) with its options (RFC 2347, 2348, 7440), as linux-msm/tqftpserv serves it to a
 * Qualcomm modem on Linux and the community's pong-baseband (PongModemFiles.h) on this platform: a read or a write
 * request comes to the service's port (0x4006), and every packet of that transfer goes through a port of the transfer's
 * own (0x4010 to 0x4013), which is let go with DEL_CLIENT when the transfer ends.  A block is 512 bytes at most (TFTP's
 * own size: the largest packet this service had sent on the phone's link was 416 bytes, and a block needs a receiving
 * intent of its size on the modem's side) and one block is in flight at a time (wsize 1); what is not answered within
 * its timeout goes again, four times.  Two clients may write one file at once, as tqftpserv lets them.
 * What is served: files under /readwrite/, kept in memory (the modem first writes a server-check file and reads it
 * back: on the first session of v273 it asked for that seven times and the probe refused it).  Nothing under
 * /readonly/ yet: the modem reads its configuration files (mcfg) from there; a request for one is said and answered
 * "not found", as a Linux phone answers that has no such files, until the modem partition is read for them.  Nothing
 * else of the phone's storage is reached and nothing is written to it. */
constexpr uint32_t kTftpTransfer = 0x4010;
constexpr unsigned kTftpSessions = 4, kTftpBlock = 512, kTftpPacket = kTftpBlock + 4, kTftpPath = 96;
constexpr unsigned kTftpFiles = 8, kTftpFileMost = 64 * 1024;
constexpr unsigned kTftpTimeoutMs = 2000, kTftpTries = 5, kTftpLifeMs = 30000, kTftpLines = 16;
constexpr int kErrNoEntry = 2;

struct TftpFile { bool used; char name[kTftpPath]; uint8_t *data; uint32_t bytes, allocated; };
struct TftpTransfer {
    bool used, write, pending, retiring, done, terminal, oack, error;
    uint32_t node, port, sequence, block, timeout, tries, options;
    unsigned repeats;                      /* how many times the client's last block came again since the transfer moved */
    uint64_t offset, remaining, deadline, life;
    int file;                              /* a file of the store, or -1 */
    uint32_t packetBytes, dataBytes;
    char name[kTftpPath];                  /* what was asked for, as it was written in the request */
    uint8_t packet[kTftpPacket];
};
TftpTransfer gTftp[kTftpSessions];
TftpFile gTftpFiles[kTftpFiles];
unsigned gTftpRequests, gTftpLines, gTftpFirmware, gTftpReads, gTftpWrites, gTftpReadDone, gTftpWriteDone;
unsigned gTftpErrors, gTftpDropped, gTftpAgain, gTftpRetired;
uint64_t gTftpReported[2];
uint32_t gTftpLastError, gTftpHeld;
uint64_t gTftpReadBytes, gTftpWriteBytes, gTftpBegan;

static uint64_t tftpNow()
{
    if (!gTftpBegan) gTftpBegan = mach_absolute_time();
    uint64_t ns = 0;
    absolutetime_to_nanoseconds(mach_absolute_time() - gTftpBegan, &ns);
    return ns / 1000000;
}
static unsigned tftpBe16(const uint8_t *p) { return unsigned(p[0]) << 8 | p[1]; }
static void tftpPut16(uint8_t *p, unsigned n) { p[0] = uint8_t(n >> 8); p[1] = uint8_t(n); }
/* A word of the request: printable letters up to a closing zero. */
static bool tftpString(const uint8_t *p, unsigned bytes, unsigned &at, char *out, unsigned cap)
{
    unsigned used = 0;
    while (at < bytes && p[at]) {
        if (used + 1 >= cap || p[at] < 32 || p[at] > 126) return false;
        out[used++] = static_cast<char>(p[at++]);
    }
    if (at >= bytes) return false;
    ++at;
    out[used] = 0;
    return used != 0;
}
static bool tftpNumber(const char *p, uint64_t &value)
{
    if (!*p) return false;
    value = 0;
    for (; *p; ++p) {
        if (*p < '0' || *p > '9' || value > (UINT64_MAX - unsigned(*p - '0')) / 10) return false;
        value = value * 10 + unsigned(*p - '0');
    }
    return true;
}
/* What a name asks for: 1 a file of the store (a plain name under /readwrite/), 0 a file of the modem's firmware (the
 * four prefixes tqftpserv maps to its firmware directory), -1 nothing this service answers. */
static int tftpPath(const char *in, char *out, unsigned cap)
{
    static const char *const firmware[] = {"/readonly/firmware/image/", "/readonly/vendor/firmware_mnt/image/",
                                           "/readonly/vendor/firmware/", "/readonly/firmware/"};
    const char *rest = nullptr;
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
}
static int tftpFind(const char *name)
{
    for (unsigned i = 0; i < kTftpFiles; ++i) {
        if (gTftpFiles[i].used && !strcmp(gTftpFiles[i].name, name)) return int(i);
    }
    return -1;
}
/* The file a transfer works on: for a read an existing one (ENOENT when there is none); for a write the file begun
 * again, or a new one (ENOMEM when all eight are taken).  A write that declares more than a file holds is refused. */
static int tftpOpen(TftpTransfer &t, uint64_t declared)
{
    if (t.write && declared && declared > kTftpFileMost) return kErrTooBig;   /* before anything is made for it */
    int at = tftpFind(t.name);
    if (!t.write) {
        if (at < 0) return kErrNoEntry;
        t.file = at;
        t.remaining = gTftpFiles[at].bytes;
        return 0;
    }
    if (at < 0) {
        for (unsigned i = 0; i < kTftpFiles && at < 0; ++i) {
            if (!gTftpFiles[i].used) at = int(i);
        }
        if (at < 0) return kErrNoMemory;
        TftpFile &fresh = gTftpFiles[at];
        fresh.data = static_cast<uint8_t *>(IOMallocData(kTftpFileMost));
        if (!fresh.data) return kErrNoMemory;
        fresh.used = true;
        fresh.allocated = kTftpFileMost;
        fresh.name[0] = 0;
        gTftpHeld += kTftpFileMost;
    }
    TftpFile &f = gTftpFiles[at];
    memcpy(f.name, t.name, sizeof f.name);
    f.bytes = 0;
    t.file = at;
    return 0;
}
/* A packet is ready: it goes at once (tftpFlush), and when it is not answered it goes again four times after its timeout. */
static void tftpQueue(TftpTransfer &t, unsigned bytes)
{
    t.packetBytes = bytes;
    t.pending = true;
    t.deadline = 0;
    t.tries = 0;
}
/* One packet of a transfer, from its own port.  False when the link cannot take it now: it is tried again at the next poll. */
static bool tftpSend(TftpTransfer &t, unsigned index)
{
    static uint8_t pkt[32 + kTftpPacket];
    if (!gIpcrtr || !gIpcrtr->up) return false;
    const uint32_t len = t.packetBytes, total = (32 + len + 3) & ~3u;
    const uint32_t h[8] = {1, 1, kApps, kTftpTransfer + index, 0, len, t.node, t.port};
    memcpy(pkt, h, 32);
    memcpy(pkt + 32, t.packet, len);
    for (uint32_t i = 32 + len; i < total; ++i) pkt[i] = 0;
    return qcom_glink_send(&gGlink, gIpcrtr, pkt, total) == QcomGlinkOk;
}
/* What is to go goes when the link can take it, and the transfer's clock starts with it. */
static void tftpFlush(TftpTransfer &t, unsigned index);

/* An error packet ends a transfer: the packet goes at once, and the transfer is let go at the next poll. */
static void tftpRefuse(TftpTransfer &t, unsigned code, const char *why)
{
    static const char text[] = "File unavailable";
    if (gTftpLines < kTftpLines) {
        ++gTftpLines;
        IOLog("THOR SERVE V274: tftp request %u: %s: refused with error %u (%s)\n", gTftpRequests, t.name, code, why);
    }
    ++gTftpErrors;
    gTftpLastError = code;
    tftpPut16(t.packet, 5);
    tftpPut16(t.packet + 2, code);
    memcpy(t.packet + 4, text, sizeof text);
    t.done = true;
    t.error = true;
    tftpQueue(t, 4 + sizeof text);
    tftpFlush(t, unsigned(&t - gTftp));
}
static void tftpData(TftpTransfer &t)
{
    const TftpFile &f = gTftpFiles[t.file];
    const uint32_t wanted = t.remaining < t.block ? uint32_t(t.remaining) : t.block;
    tftpPut16(t.packet, 3);
    tftpPut16(t.packet + 2, t.sequence);
    if (wanted) memcpy(t.packet + 4, f.data + t.offset, wanted);
    t.dataBytes = wanted;
    t.terminal = wanted < t.block;
    tftpQueue(t, wanted + 4);
}
static unsigned tftpOption(TftpTransfer &t, unsigned bytes, const char *key, uint64_t value)
{
    const unsigned n = unsigned(strlen(key)) + 1;
    if (bytes + n + 24 > kTftpPacket) return bytes;
    memcpy(t.packet + bytes, key, n);
    const int count = snprintf(reinterpret_cast<char *>(t.packet + bytes + n), 24, "%llu", (unsigned long long)value);
    return count > 0 && count < 24 ? bytes + n + unsigned(count) + 1 : bytes;
}
static void tftpRelease(TftpTransfer &t);

/* A read or a write request on the service's port. */
static void tftpRequest(uint32_t srcNode, uint32_t srcPort, const uint8_t *q, uint32_t n)
{
    ++gTftpRequests;
    /* the client asks again for what it asked: its request or our first answer was lost, and that answer goes again;
     * a client that asks for the next file from the port of a transfer that said its last word ends that one: it is let go
     * at the next poll, after this answer, and the new transfer speaks from another port (a repeat of the old transfer's
     * last block cannot then be taken for the new file's first) */
    for (auto &t : gTftp) {
        if (t.used && !t.retiring && t.node == srcNode && t.port == srcPort) {
            if (t.done) {
                t.retiring = true;
                break;
            }
            if (t.packetBytes) { t.pending = true; tftpFlush(t, unsigned(&t - gTftp)); }
            return;
        }
    }
    int slot = -1;
    for (unsigned i = 0; i < kTftpSessions && slot < 0; ++i) {
        if (!gTftp[i].used) slot = int(i);
    }
    if (slot < 0) { ++gTftpDropped; return; }
    TftpTransfer &t = gTftp[slot];
    bzero(&t, sizeof t);
    t.used = true;
    t.node = srcNode;
    t.port = srcPort;
    t.file = -1;
    t.block = 512;
    t.timeout = kTftpTimeoutMs;
    t.life = tftpNow() + kTftpLifeMs;
    const unsigned opcode = n < 2 ? 0 : tftpBe16(q);
    if (opcode != 1 && opcode != 2) { t.used = false; ++gTftpDropped; return; }
    t.write = opcode == 2;
    unsigned at = 2;
    char asked[kTftpPath * 2], mode[24];
    if (!tftpString(q, n, at, asked, sizeof asked) || !tftpString(q, n, at, mode, sizeof mode)) {
        (void)snprintf(t.name, sizeof t.name, "(no name)");
        tftpRefuse(t, 4, "a request without a name and a mode");
        return;
    }
    (void)snprintf(t.name, sizeof t.name, "%s", asked);
    for (char *c = mode; *c; ++c) {
        if (*c >= 'A' && *c <= 'Z') *c += static_cast<char>('a' - 'A');
    }
    if (strcmp(mode, "octet")) { tftpRefuse(t, 4, "a mode that is not octet"); return; }
    char name[kTftpPath];
    const int kind = tftpPath(asked, name, sizeof name);
    if (kind == 0) {
        ++gTftpFirmware;
        tftpRefuse(t, t.write ? 2 : 1, t.write ? "a write under the directories of the firmware, which are not served" : "a file of the firmware: none is served yet");
        return;
    }
    if (kind < 0) { tftpRefuse(t, 2, "a name outside the store"); return; }
    (void)snprintf(t.name, sizeof t.name, "%s", name);
    uint64_t declared = 0, seek = 0, readSize = 0;
    uint32_t options = 0;
    while (at < n) {
        if (!q[at]) {                       /* Qualcomm requests end with zero-filled bytes: no option follows */
            bool zero = true;
            for (unsigned i = at; i < n; ++i) zero &= q[i] == 0;
            if (zero) break;
        }
        char key[24], value[32];
        uint64_t number = 0;
        if (!tftpString(q, n, at, key, sizeof key) || !tftpString(q, n, at, value, sizeof value)) {
            tftpRefuse(t, 8, "an option that is not text");
            return;
        }
        for (char *c = key; *c; ++c) {
            if (*c >= 'A' && *c <= 'Z') *c += static_cast<char>('a' - 'A');
        }
        static const char *const known[] = {"blksize", "timeoutms", "timeout", "tsize", "wsize", "windowsize", "rsize", "seek"};
        bool is = false;
        for (const char *k : known) is |= !strcmp(key, k);
        if (!is) continue;
        /* older Qualcomm TFTP writes -1 for a size or a place that is not given */
        if ((!strcmp(key, "seek") || !strcmp(key, "tsize")) && !strcmp(value, "-1")) continue;
        if (!tftpNumber(value, number)) { tftpRefuse(t, 8, "an option without a number"); return; }
        if ((!strcmp(key, "seek") || !strcmp(key, "tsize")) && (number == UINT32_MAX || number == UINT64_MAX)) continue;
        unsigned bit = 0;
        if (!strcmp(key, "blksize")) {
            if (number < 8 || number > 65464) { tftpRefuse(t, 8, "a block size out of range"); return; }
            t.block = number > kTftpBlock ? kTftpBlock : uint32_t(number);
            bit = 1;
        } else if (!strcmp(key, "timeoutms")) {
            if (!number || number > 255000) { tftpRefuse(t, 8, "a timeout out of range"); return; }
            t.timeout = uint32_t(number);
            bit = 2;
        } else if (!strcmp(key, "timeout")) {
            if (!number || number > 255) { tftpRefuse(t, 8, "a timeout out of range"); return; }
            t.timeout = uint32_t(number * 1000);
            bit = 64;
        } else if (!strcmp(key, "tsize")) {
            declared = number;
            bit = 4;
        } else if (!strcmp(key, "wsize") || !strcmp(key, "windowsize")) {
            if (!number || number > 65535) { tftpRefuse(t, 8, "a window out of range"); return; }
            bit = !strcmp(key, "wsize") ? 8 : 128;
        } else if (!strcmp(key, "rsize")) {
            if (number > 128ull * 1024 * 1024) { tftpRefuse(t, 8, "a read size out of range"); return; }
            readSize = number;
            bit = 16;
        } else {
            seek = number;
            bit = 32;
        }
        if (options & bit) { tftpRefuse(t, 8, "an option given twice"); return; }
        options |= bit;
    }
    t.options = options;
    if (gTftpLines < kTftpLines) {
        ++gTftpLines;
        IOLog("THOR SERVE V274: tftp request %u: a %s of /readwrite/%s from %u:%#x (%u bytes of request; options %#x; block %u)\n",
              gTftpRequests, t.write ? "write" : "read", t.name, srcNode, srcPort, n, options, t.block);
    }
    const int error = tftpOpen(t, declared);
    if (error) {
        tftpRefuse(t, error == kErrNoEntry ? 1 : error == kErrTooBig ? 3 : 2,
                   error == kErrNoEntry ? "no such file" : error == kErrTooBig ? "more than a file of the store holds" : "the store has no room");
        return;
    }
    if (!t.write && seek > t.remaining) { tftpRefuse(t, 2, "a place beyond the file"); return; }
    t.offset = seek;
    t.remaining -= seek;
    if (!t.write && readSize && t.remaining > readSize) t.remaining = readSize;
    if (t.write) ++gTftpWrites; else ++gTftpReads;
    if (options) {
        unsigned bytes = 2;
        tftpPut16(t.packet, 6);                         /* OACK: the options as they are taken */
        if (options & 1) bytes = tftpOption(t, bytes, "blksize", t.block);
        if (options & 2) bytes = tftpOption(t, bytes, "timeoutms", t.timeout);
        if (options & 64) bytes = tftpOption(t, bytes, "timeout", t.timeout / 1000);
        if (options & 4) bytes = tftpOption(t, bytes, "tsize", t.write ? declared : t.remaining + seek);
        if (options & 8) bytes = tftpOption(t, bytes, "wsize", 1);
        if (options & 128) bytes = tftpOption(t, bytes, "windowsize", 1);
        if (options & 16) bytes = tftpOption(t, bytes, "rsize", readSize);
        if (options & 32) bytes = tftpOption(t, bytes, "seek", seek);
        t.oack = !t.write;                              /* the reader acknowledges the options with block 0 first */
        t.sequence = t.write ? 0 : 1;
        tftpQueue(t, bytes);
    } else if (t.write) {
        tftpPut16(t.packet, 4);                         /* the writer is told to begin with block 1 */
        tftpPut16(t.packet + 2, 0);
        tftpQueue(t, 4);
    } else {
        t.sequence = 1;
        tftpData(t);
    }
    tftpFlush(t, unsigned(slot));
}

/* The transfer is over: its port is let go before the modem (DEL_CLIENT), and its place is free. */
static void tftpRelease(TftpTransfer &t)
{
    const uint32_t index = uint32_t(&t - gTftp);
    t.used = false;
    t.pending = false;
    ++gTftpRetired;
    const uint32_t body[3] = {6, kApps, kTftpTransfer + index};
    (void)send(6, kModem, kControl, kControl, reinterpret_cast<const uint8_t *>(body), sizeof body);
}
/* What is to go goes when the link can take it, and the transfer's clock starts with it. */
static void tftpFlush(TftpTransfer &t, unsigned index)
{
    if (!t.pending) return;
    if (!tftpSend(t, index)) { ++gTftpAgain; return; }
    t.pending = false;
    t.deadline = tftpNow() + t.timeout;
    /* it lives at least its timeout and five seconds past its word; a refused request is let go at once, and a
     * transfer that said its last word lives two timeouts more, for a repeat of the client's last block */
    if (t.life < t.deadline + 5000) t.life = t.deadline + 5000;
    if (t.error) t.retiring = true;
    else if (t.done) t.life = t.deadline + t.timeout;
}

/* A packet to the port of a transfer: its acknowledgement or its data. */
static void tftpIncoming(unsigned index, uint32_t srcNode, uint32_t srcPort, const uint8_t *q, uint32_t n)
{
    TftpTransfer &t = gTftp[index];
    if (!t.used || t.retiring || t.node != srcNode || t.port != srcPort) return;
    /* A transfer lives thirty seconds (or its timeout and five seconds) past the last word of its client that MOVED it;
     * a packet that moves nothing does not keep it (a reading found that any packet did, so a client could hold a place
     * all day by repeating one block or one acknowledgement) */
    const uint64_t life = tftpNow() + (t.timeout + 5000 > kTftpLifeMs ? t.timeout + 5000 : kTftpLifeMs);
    const uint64_t before = t.life;
    if (n < 2) return;
    const unsigned opcode = tftpBe16(q);
    if (opcode == 5) { ++gTftpErrors; gTftpLastError = 5; t.retiring = true; return; }   /* the client gave up */
    if (n < 4) return;
    const unsigned block = tftpBe16(q + 2);
    if (!t.write && opcode == 4 && n == 4 && !t.pending) {
        if (t.oack) {
            if (block) return;
            t.oack = false;
            t.life = life;
            tftpData(t);
            tftpFlush(t, index);
            return;
        }
        /* its last acknowledgement came again (our last block was not heard): that block goes again, at once; it moves nothing,
         * so the read is let go at its time if nothing else comes */
        if (block + 1 == t.sequence) { const uint64_t held = t.life; t.pending = true; tftpFlush(t, index); t.life = held; return; }
        if (block == t.sequence) {
            t.life = life;
            gTftpReadBytes += t.dataBytes;
            t.offset += t.dataBytes;
            t.remaining -= t.dataBytes;
            if (t.terminal) { ++gTftpReadDone; t.retiring = true; }
            else { ++t.sequence; tftpData(t); }
            tftpFlush(t, index);
        }
    } else if (t.write && opcode == 3 && n <= t.block + 4) {
        if (block == t.sequence) {                                       /* its block came again: our acknowledgement goes again, at once */
            const bool finished = t.done;
            t.pending = true;
            tftpFlush(t, index);
            t.life = before;                                            /* what was said goes again, and the time is as it was */
            if (!finished && ++t.repeats < kTftpTries) t.life = life;    /* our acknowledgement was not heard: at most four such keep it */
            return;
        }
        if (t.done || t.pending || block != t.sequence + 1) return;
        t.life = life;
        t.repeats = 0;
        TftpFile &f = gTftpFiles[t.file];
        const unsigned length = n - 4;
        if (t.offset + length > f.allocated) { tftpRefuse(t, 3, "the file is full"); return; }
        if (length) memcpy(f.data + t.offset, q + 4, length);
        ++t.sequence;
        t.offset += length;
        f.bytes = uint32_t(t.offset);
        gTftpWriteBytes += length;
        tftpPut16(t.packet, 4);
        tftpPut16(t.packet + 2, block);
        tftpQueue(t, 4);
        if (length < t.block) { t.done = true; ++gTftpWriteDone; }
        /* said at once: the client's next block is taken before it is looked for again */
        tftpFlush(t, index);
    }
}
/* After every poll: what is to go goes, what is not answered goes again, and what has lived its time is let go.  A transfer
 * that said its last word (a finished write) sends nothing more and lives two timeouts past it. */
static void tftpPoll()
{
    const uint64_t now = tftpNow();
    for (unsigned i = 0; i < kTftpSessions; ++i) {
        TftpTransfer &t = gTftp[i];
        if (!t.used) continue;
        if (t.retiring) { tftpRelease(t); continue; }
        /* a transfer that said its last word is no failure when its time comes (it was counted as an error) */
        if (now >= t.life) { if (!t.done) { ++gTftpErrors; gTftpLastError = 9; } tftpRelease(t); continue; }
        /* a transfer that said its last word sends nothing more of itself: only a repeat of the client's block is answered */
        if (!t.done && !t.pending && now >= t.deadline) {
            if (++t.tries >= kTftpTries) { ++gTftpErrors; gTftpLastError = 10; tftpRelease(t); continue; }
            t.pending = true;
        }
        tftpFlush(t, i);
    }
}
static void tftpReset()
{
    for (auto &t : gTftp) t = TftpTransfer{};
    for (auto &t : gTftp) t.file = -1;
}
static void tftpTeardown()
{
    tftpReset();
    for (auto &f : gTftpFiles) {
        if (f.data) IOFreeData(f.data, f.allocated);
        f = TftpFile{};
    }
    gTftpHeld = 0;
}
static unsigned tftpFilesHeld()
{
    unsigned n = 0;
    for (const auto &f : gTftpFiles) n += f.used;
    return n;
}
/* A line when anything changed since the last one (at most one a report). */
static void tftpReport(uint64_t ms)
{
    const unsigned sum = gTftpRequests + gTftpReadDone + gTftpWriteDone + gTftpErrors + gTftpDropped + gTftpAgain;
    if (sum == gTftpReported[0] && gTftpReadBytes + gTftpWriteBytes == gTftpReported[1]) return;
    gTftpReported[0] = sum;
    gTftpReported[1] = gTftpReadBytes + gTftpWriteBytes;
    IOLog("THOR SERVE V274: t=%llums tftp requests=%u reads=%u done=%u writes=%u done=%u firmware=%u errors=%u dropped=%u "
          "again=%u retired=%u; read %llu B, written %llu B; files=%u held=%u KiB; last error %u\n",
          (unsigned long long)ms, gTftpRequests, gTftpReads, gTftpReadDone, gTftpWrites, gTftpWriteDone, gTftpFirmware, gTftpErrors,
          gTftpDropped, gTftpAgain, gTftpRetired, (unsigned long long)gTftpReadBytes, (unsigned long long)gTftpWriteBytes,
          tftpFilesHeld(), gTftpHeld >> 10, gTftpLastError);
}

