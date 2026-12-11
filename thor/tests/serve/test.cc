// Host harness of ThorMssServe.inc's QRTR/QMI layer (the v237 intake's; the eighth group is v264's and v267's: the kept modem;
// the ninth (v274) the file service of the modem: TFTP over QRTR, the files of /readwrite kept in memory and served, the
// firmware's answered not found; v273 had it as a probe).
#define THOR_SERVE_HOST_TEST 1
#include "mock.h"
#include "QcomScm.h"
#include "QcomGlink.h"
#include "QcomSmem.h"
#include "ThorUimStatus.h"
#include "ThorBasebandState.h"
#include "ThorMssServe.inc"
using namespace ThorServe;

struct Sent { uint32_t type, srcNode, srcPort, dstNode, dstPort; vector<uint8_t> body; };
static vector<Sent> gSent;
static bool gAccept = true;
extern "C" int qcom_glink_send(QcomGlink *, QcomGlinkChannel *, const void *data, uint32_t n)
{
    if (!gAccept) return QcomGlinkAgain;
    const uint8_t *p = static_cast<const uint8_t *>(data);
    auto rd32 = [&](unsigned o) { return p[o] | p[o + 1] << 8 | p[o + 2] << 16 | uint32_t(p[o + 3]) << 24; };
    gSent.push_back({rd32(4), rd32(8), rd32(12), rd32(24), rd32(28), vector<uint8_t>(p + 32, p + n)});
    return QcomGlinkOk;
}
// Not exercised here: linkStart/run need real SMEM contents.
extern "C" int qcom_smem_partition(const QcomSmem *, uint16_t, uint16_t, QcomSmemPartition *) { return -1; }
extern "C" int qcom_smem_alloc(const QcomSmem *, const QcomSmemPartition *, uint16_t, uint32_t) { return -1; }
extern "C" int qcom_smem_find(const QcomSmem *, const QcomSmemPartition *, uint16_t, uint32_t *, uint32_t *) { return -7; }
extern "C" int qcom_smem_mss_host_stop(const QcomSmem *, uint32_t *) { return -1; }
extern "C" int qcom_smem_mss_inbound(const QcomSmem *, uint32_t *) { return -1; }
extern "C" void qcom_glink_init(QcomGlink *, QcomGlinkFifo, QcomGlinkFifo, void (*)(void *), void *) {}
extern "C" QcomGlinkChannel *qcom_glink_channel(QcomGlink *, const char *, uint32_t, uint32_t, uint8_t *, const QcomGlinkClient *, void *, int) { return nullptr; }
extern "C" int qcom_glink_poll(QcomGlink *) { return 0; }
extern "C" void qcom_glink_set_rx(QcomGlink *, volatile uint8_t *, uint32_t) {}

static QcomGlinkChannel chan{};

static vector<uint8_t> operator+(vector<uint8_t> a, const vector<uint8_t> &b) { a.insert(a.end(), b.begin(), b.end()); return a; }
static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | uint32_t(p[3]) << 24; }
static uint16_t rd16(const uint8_t *p) { return uint16_t(p[0] | p[1] << 8); }
static vector<uint8_t> bytes(const uint32_t *w, unsigned n) { vector<uint8_t> v(n * 4); memcpy(v.data(), w, n * 4); return v; }
static vector<uint8_t> str(const char *s) { return vector<uint8_t>(s, s + strlen(s)); }
static vector<uint8_t> packet(uint32_t type, uint32_t srcNode, uint32_t srcPort, uint32_t dstNode, uint32_t dstPort, const vector<uint8_t> &body)
{
    vector<uint8_t> p(32 + ((body.size() + 3) & ~3u), 0);
    const uint32_t h[8] = {1, type, srcNode, srcPort, 0, uint32_t(body.size()), dstNode, dstPort};
    memcpy(p.data(), h, 32); memcpy(p.data() + 32, body.data(), body.size());
    return p;
}
static vector<uint8_t> server(uint32_t service, uint32_t instance, uint32_t node, uint32_t port)
{
    const uint32_t c[5] = {4, service, instance, node, port}; return bytes(c, 5);
}
// QMI message: flags, transaction, message id, TLV length. Requests carry flags 0, responses 2.
static vector<uint8_t> qmi(uint8_t flags, uint16_t txn, uint16_t msg, const vector<uint8_t> &tlvs)
{
    vector<uint8_t> q = {flags, uint8_t(txn), uint8_t(txn >> 8), uint8_t(msg), uint8_t(msg >> 8), uint8_t(tlvs.size()), uint8_t(tlvs.size() >> 8)};
    q.insert(q.end(), tlvs.begin(), tlvs.end()); return q;
}
static vector<uint8_t> tlv(uint8_t tag, const vector<uint8_t> &v) { vector<uint8_t> t = {tag, uint8_t(v.size()), uint8_t(v.size() >> 8)}; t.insert(t.end(), v.begin(), v.end()); return t; }
static vector<uint8_t> u32(uint32_t v) { vector<uint8_t> b(4); memcpy(b.data(), &v, 4); return b; }
// rmtfs iovec {sector, absolute buffer address, sectors}
static vector<uint8_t> entry(uint32_t sector, uint32_t phys, uint32_t sectors) { return u32(sector) + u32(phys) + u32(sectors); }

/* v279: the storage driver's two functions, stood in here: one file of the firmware volume, 1536 bytes, and a count of
 * the reads.  A path other than the one below is "not there"; the big file exists and is 5 MiB (larger than the cache). */
static unsigned gVolumeReads;
static uint8_t gVolumeFile[1536];
extern "C" int thor_modem_file_load(const char *path, void *dst, uint32_t cap, uint32_t *bytes)
{
    if (!path || !dst || !bytes || !cap) return EINVAL;
    if (!strcmp(path, "image/modem_pr/mcfg/test.mcfg")) {
        ++gVolumeReads;
        if (sizeof gVolumeFile > cap) return E2BIG;
        memcpy(dst, gVolumeFile, sizeof gVolumeFile);
        *bytes = sizeof gVolumeFile;
        return 0;
    }
    if (!strcmp(path, "image/modem_pr/mcfg/big.mcfg")) { *bytes = 0; return E2BIG; }
    return ENOENT;
}

static int failures = 0;
static void expect(bool ok, const char *what) { if (!ok) { ++failures; printf("  FAIL %s\n", what); } else printf("  ok   %s\n", what); }
static void deliver(const vector<uint8_t> &p) { receive(nullptr, &chan, p.data(), uint32_t(p.size())); pump(); }
static const Sent &only() { static Sent empty{}; return gSent.size() == 1 ? gSent[0] : empty; }

int main()
{
    expect(thorMssRunning(QcomSmemOk, 0, QcomSmemOk, QcomMssReady), "baseband READY proves out of reset");
    expect(!thorMssRunning(QcomSmemMissing, 0, QcomSmemOk, QcomMssReady), "missing host stop signal is unknown");
    expect(!thorMssRunning(QcomSmemOk, 0, QcomSmemUnstable, QcomMssReady), "unstable remote state is unknown");
    expect(!thorMssRunning(QcomSmemOk, 1, QcomSmemOk, QcomMssReady), "stop requested overrides stale READY");
    expect(!thorMssRunning(QcomSmemOk, 0, QcomSmemOk, 0), "lack of READY does not establish reset state");
    expect(!thorMssRunning(QcomSmemOk, 0, QcomSmemOk, QcomMssReady | QcomMssFatal), "fatal overrides READY");
    expect(!thorMssRunning(QcomSmemOk, 0, QcomSmemOk, QcomMssReady | QcomMssStopAck), "STOP_ACK overrides READY");
    expect(!thorMssRunning(QcomSmemOk, 0, QcomSmemOk, QcomMssReady | QcomMssShutdownAck), "SHUTDOWN_ACK overrides READY");

    setvbuf(stdout, nullptr, _IONBF, 0);   // a line is not lost when a run dies
    chan.up = 1; gIpcrtr = &chan;
    expect(rfsSetup(), "RMTFS buffer mapped and assigned");
    expect(gRfsReady && gAssigned && gBufBytes == 0x280000 && gBufPhys == 0xfed24000, "buffer lease is 0xfed24000 + 0x280000");

    printf("[1] modem HELLO -> our HELLO, locator and rmtfs announcements\n");
    const vector<uint8_t> hello = bytes((const uint32_t[]){2, 0, 0, 0, 0}, 5);
    deliver(packet(2, 0, kControl, 0xffffffffu, kControl, hello));
    expect(gSent.size() == 4, "exactly four packets follow the HELLO");
    if (gSent.size() == 4) {
        const auto &h = gSent[0];
        expect(h.type == 2 && h.srcNode == 1 && h.srcPort == kControl && h.dstNode == 0xffffffffu && h.dstPort == kControl && h.body.size() == 20,
               "our HELLO is version 1 from node 1 to the broadcast control port");
        if (h.type != 2 || h.srcNode != 1 || h.srcPort != kControl || h.dstNode != 0xffffffffu || h.dstPort != kControl || h.body.size() != 20)
            printf("  hello type=%u src=%u:%#x dst=%#x:%#x body=%zu\n", h.type, h.srcNode, h.srcPort, h.dstNode, h.dstPort, h.body.size());
        expect(gSent[1].type == 4 && rd32(&gSent[1].body[0]) == 4 && rd32(&gSent[1].body[4]) == 0x40 && rd32(&gSent[1].body[8]) == 0x101 &&
               rd32(&gSent[1].body[12]) == 1 && rd32(&gSent[1].body[16]) == 0x4002 && gSent[1].dstNode == 0 && gSent[1].dstPort == kControl,
               "locator NEW_SERVER: service 0x40 instance 0x101 node 1 port 0x4002 to the modem control port");
        expect(gSent[2].type == 4 && rd32(&gSent[2].body[4]) == 14 && rd32(&gSent[2].body[8]) == 1 && rd32(&gSent[2].body[12]) == 1 &&
               rd32(&gSent[2].body[16]) == 0x4001, "rmtfs NEW_SERVER: service 14 instance 1 node 1 port 0x4001");
        // v273: the file service is announced too (a probe: nothing is served)
        expect(gSent[3].type == 4 && rd32(&gSent[3].body[0]) == 4 && rd32(&gSent[3].body[4]) == 4096 && rd32(&gSent[3].body[8]) == 1 &&
               rd32(&gSent[3].body[12]) == 1 && rd32(&gSent[3].body[16]) == kTftpPort && gSent[3].srcPort == kControl &&
               gSent[3].dstNode == 0 && gSent[3].dstPort == kControl,
               "tftp NEW_SERVER: service 4096 instance 1 node 1 port 0x4006 to the modem control port");
    }
    deliver(packet(2, 0, kControl, 0xffffffffu, kControl, hello));
    expect(gSent.size() == 4, "a repeated HELLO changes nothing");

    printf("[2] service advertisements\n");
    deliver(packet(4, 0, kControl, 1, kControl, server(66, 0xb401, 0, 2)));
    deliver(packet(4, 0, kControl, 1, kControl, server(43, 0x1202, 0, 1)));
    deliver(packet(4, 0, kControl, 1, kControl, server(kDmsService, 1, 0, 0x21)));
    deliver(packet(4, 0, kControl, 1, kControl, server(kUimService, 1, 0, 0x40)));
    deliver(packet(4, 0, kControl, 1, kControl, server(kNasService, 1, 0, 0x3)));
    deliver(packet(4, 0, kControl, 1, kControl, server(kWdsService, 1, 0, 0x4)));
    expect(gServers == 6 && gDmsPeer == 0x21 && gUimPeer == 0x40, "six servers recorded, DMS and UIM ports remembered");
    expect((gServiceMask & 0x80e) == 0x80e, "WDS, DMS, NAS and UIM set in the service mask");

    printf("[3] locator, compared byte for byte with the v227 trial's verified reply\n");
    const auto lookup = [&](const char *name, uint16_t msg, uint32_t offset) {
        vector<uint8_t> t = tlv(1, str(name));
        if (offset) t = t + tlv(0x10, u32(offset));
        gSent.clear(); deliver(packet(1, 0, 0x30, 1, kPdmPort, qmi(0, 7, msg, t)));
    };
    const auto request = [&](const char *name) { return qmi(0, 7, 0x21, tlv(1, str(name))); };
    lookup("tms/servreg", 0x21, 0);
    expect(gSent.size() == 1 && only().type == 1 && only().srcPort == kPdmPort && only().dstNode == 0 && only().dstPort == 0x30 &&
           only().body[0] == 2 && only().body[1] == 7 && only().body[3] == 0x21, "locator reply goes back to the requester from port 0x4002");
    {
        // The same request through ThorPdLocator::respond, the code that answered the real modem in v227.
        const vector<uint8_t> q = request("tms/servreg");
        ThorPdLocator::Wire wire{};
        ThorQrtrProbe::Receiver r{};
        const uint32_t header[8] = {1, 1, 0, 0x30, 0, uint32_t(q.size()), 1, 0x4002};
        r.completed = true; r.used = 32 + ((q.size() + 3) & ~3u); memcpy(r.bytes, header, 32);
        for (size_t i = 0; i < q.size(); ++i) r.bytes[32 + i] = q[i];
        const bool ok = ThorPdLocator::respond(r, 1, 0, wire);
        expect(ok, "v227 locator code accepts the same request");
        if (ok) {
            int first = -1;
            const unsigned n = unsigned(wire.size - 32);
            for (unsigned i = 0; i < n && first < 0; ++i) if (wire.bytes[32 + i] != only().body[i]) first = int(i);
            printf("  v227 wire body %u bytes, ours %zu bytes, first difference at %d\n", n, only().body.size(), first);
            expect(first < 0 && only().body.size() == n, "'tms/servreg' reply is identical to the v227 wire answer");
        }
        expect(wire.totalDomains == 7 && wire.listedDomains == 7 && only().body[17] == 7 && only().body[27] == 7, "all seven domains listed");
    }
    lookup("tms/pddump_disabled", 0x21, 0);
    expect(gSent.size() == 1 && only().body[10] == 0 && only().body[14] == 0x10 && only().body[17] == 0 && only().body[27] == 0,
           "unknown service name answers zero domains");
    lookup("gps/gps_service", 0x21, 0);
    expect(gSent.size() == 1 && only().body[17] == 1 && only().body[27] == 1, "gps/gps_service answers one domain");
    lookup("tms/servreg", 0x21, 5);
    expect(gSent.size() == 1 && only().body[17] == 7 && only().body[27] == 2 && only().body[28] == 16 &&
               !memcmp(&only().body[29], "msm/slpi/root_pd", 16) && only().body[54] == 18 &&
               !memcmp(&only().body[55], "msm/slpi/sensor_pd", 18) && rd16(&only().body[5]) == 75 && only().body.size() == 84,   // 82 bytes, padded to four
           "domain_list_index 5 returns the last 2 of 7");
    lookup("tms/servreg", 0x22, 0);
    expect(gSent.size() == 1 && only().body[7] == 2 && only().body[10] == 1 && only().body[12] == 94 && rd16(&only().body[5]) == 7,
           "an unsupported locator message answers QMI error 94");

    printf("[4] rmtfs: open, buffer, reads, writes\n");
    const auto rfs = [&](uint16_t txn, uint16_t msg, const vector<uint8_t> &tlvs) { gSent.clear(); deliver(packet(1, 0, 0x41, 1, kRmtfsPort, qmi(0, txn, msg, tlvs))); };
    const char *names[4] = {"/boot/modem_fs1", "/boot/modem_fs2", "/boot/modem_fsg", "/boot/modem_fsc"};
    for (uint16_t i = 0; i < 4; ++i) {
        rfs(i, 0x01, tlv(1, str(names[i])));
        expect(gSent.size() == 1 && only().body[0] == 2 && only().body[1] == i && only().body[3] == 1 && only().srcPort == kRmtfsPort &&
               only().dstPort == 0x41 && only().body[7] == 2 && rd16(&only().body[10]) == 0 && only().body[14] == 0x10 &&
               only().body[15] == 4 && rd32(&only().body[17]) == i && gParts[i].open && gParts[i].bytes == kPartBytes[i], names[i]);
    }
    rfs(9, 0x01, tlv(1, str("/boot/other")));
    expect(gSent.size() == 1 && rd16(&only().body[10]) == 1 && rd16(&only().body[12]) == 0x10 && !memcmp(gDisk[0].data(), gDisk[0].data(), 1),
           "an unknown path is refused with error 0x10");
    rfs(10, 0x04, tlv(1, u32(0)) + tlv(2, u32(0x100000)));
    expect(gSent.size() == 1 && only().body[14] == 0x10 && only().body[15] == 8 && rd32(&only().body[17]) == 0xfed24000 && rd32(&only().body[21]) == 0,
           "ALLOC_BUFF returns the lease address as a 64-bit value");
    rfs(11, 0x04, tlv(1, u32(0)) + tlv(2, u32(0x280001)));
    expect(gSent.size() == 1 && rd16(&only().body[10]) == 1 && rd16(&only().body[12]) == 0x10, "a buffer larger than the lease is refused");
    const auto iovec = [&](uint32_t caller, uint8_t dir, const vector<uint8_t> &entries) {
        rfs(11, 0x03, tlv(1, u32(caller)) + tlv(2, vector<uint8_t>{dir}) + tlv(3, vector<uint8_t>{uint8_t(entries.size() / 12)} + entries));
    };
    memset((void *)gBuf, 0, 0x40000);
    iovec(0, 0, entry(1000, 0xfed24000, 1) + entry(2000, 0xfed24800, 2));
    expect(gSent.size() == 1 && rd16(&only().body[10]) == 0 && gReads == 2 && gReadBytes == 1536, "read of 3 sectors from modem_fs1 accepted");
    bool same = !memcmp((const void *)gBuf, &gDisk[0][1000 * 512], 512) && !memcmp((const void *)(gBuf + 2048), &gDisk[0][2000 * 512], 1024);
    expect(same, "the modem's buffer now holds exactly the shadow's sectors");
    const uint32_t mark = 0xdeadbeef;
    for (unsigned w = 0; w < 128; ++w) memcpy((void *)(gBuf + 0x20000 + w * 4), &mark, 4);
    iovec(3, 1, entry(77, 0xfed44000, 1));
    expect(gSent.size() == 1 && rd16(&only().body[10]) == 0 && gWrites == 1, "a modem write is accepted");
    same = true; for (unsigned w = 0; w < 128; ++w) same &= memcmp(&gDisk[3][77 * 512 + w * 4], &mark, 4) != 0;
    expect(same && !memcmp(&gParts[3].shadow[77 * 512], &mark, 4), "the write landed in the RAM shadow only, never in the partition image");
    iovec(0, 0, entry(16383, 0xfed24000, 2));
    expect(gSent.size() == 1 && rd16(&only().body[10]) == 1 && gRefused == 3, "a read past the end of the partition is refused");
    iovec(0, 0, entry(0, 0xfed24000 - 512, 1));
    expect(gRefused == 4, "a transfer outside the buffer is refused");
    iovec(9, 0, entry(0, 0xfed24000, 1));
    expect(gRefused == 5, "an unknown caller id is refused");
    rfs(12, 0x05, {});
    expect(gSent.size() == 1 && only().body[14] == 0x10 && only().body[16] == 0, "GET_DEV_ERROR answers status 0");
    rfs(13, 0x77, {});
    expect(gSent.size() == 1 && rd16(&only().body[12]) == 0x1e, "an unknown rmtfs message answers error 0x1e");
    rfs(14, 0x02, tlv(1, u32(0)));
    expect(gSent.size() == 1 && rd16(&only().body[10]) == 0 && gParts[0].open, "CLOSE is acknowledged and keeps the shadow for a reopen");

    printf("[5] a reply that cannot go out yet is kept, in order, and sent later\n");
    gAccept = false; gSent.clear();
    deliver(packet(1, 0, 0x41, 1, kRmtfsPort, qmi(0, 20, 0x02, tlv(1, u32(0)))));
    deliver(packet(1, 0, 0x41, 1, kRmtfsPort, qmi(0, 21, 0x05, {})));
    expect(gSent.empty() && pending() == 2, "two replies wait while the remote has no intent");
    gAccept = true; pump();
    expect(gSent.size() == 2 && gSent[0].body[1] == 20 && gSent[1].body[1] == 21 && pending() == 0, "both leave in order once it can send");

    {
        const uint8_t query[] = {0,1,0,0x24,0,0,0};
        bool accepted = false;
        const auto dropped = gDropped;
        gAccept = false;
        for (unsigned i=0; i<4; ++i) {
            bool onWire = send(1,kModem,3,kNasPort,query,sizeof query,&accepted);
            expect(!onWire && accepted, "queued NAS query stays eligible for its matching response");
        }
        send(1,kModem,3,kNasPort,query,sizeof query,&accepted);
        expect(!accepted && gDropped == dropped+1, "a rejected NAS query cannot create a pending transaction");
        gAccept = true; pump(); gSent.clear();
    }

    {   // HELLO while the remote has no intent: nothing is announced before it leaves
        const unsigned count = unsigned(gSent.size());
        gAccept = false; gSent.clear(); gHello = gHelloQueued = gAnnounced = false;
        deliver(packet(2, 0, kControl, 0xffffffffu, kControl, hello));
        expect(gSent.empty() && pending() == 1 && !gHello && !gAnnounced, "HELLO waits and nothing is announced yet");
        gAccept = true; pump();
        expect(gSent.size() == 4 && gSent[0].type == 2 && gSent[1].type == 4 && gSent[2].type == 4 && gSent[3].type == 4 &&
               gHello && gAnnounced && pending() == 0, "HELLO, locator, rmtfs and tftp announcements leave together afterwards");
        gSent.resize(count);
    }

    printf("[6] DMS operating mode and UIM card status answers are decoded\n");
    deliver(packet(1, 0, 0x21, 1, kDmsPort, qmi(2, 1, 0x2d, tlv(2, u32(0)) + tlv(1, vector<uint8_t>{1}))));
    expect(gDmsAnswered == 1, "DMS operating-mode response counted");
    vector<uint8_t> card(15, 0); card[8] = 1;   // one slot, card absent, no applications
    deliver(packet(1, 0, 0x40, 1, kUimPort, qmi(2, 3, 0x2f, tlv(2, u32(0)) + tlv(0x10, card))));
    expect(gUimAnswered == 1, "UIM card-status response counted");
    {   // one slot with a present card and one application carrying a 7-byte AID
        vector<uint8_t> sim(9 + 6 + 14 + 7, 0); sim[8] = 1; sim[9] = 1; sim[14] = 1; sim[15 + 6] = 7;
        deliver(packet(1, 0, 0x40, 1, kUimPort, qmi(2, 4, 0x2f, tlv(2, u32(0)) + tlv(0x10, sim))));
        expect(gUimAnswered == 2, "UIM response with a present card counted");
    }
    for (const auto &l : gLogs) if (l.rfind("THOR SERVE V228: uim", 0) == 0 || l.rfind("THOR SERVE V228: dms", 0) == 0) printf("  %s", l.c_str());
    expect(gLogs.size() > 0 && gLogs[gLogs.size() - 1].find("present=1 absent=0") != string::npos, "card states parsed: present=1 absent=0");

    {
        vector<uint8_t> two(9 + 12, 0);
        two[8] = 2;
        two[9] = two[15] = 2;
        two[13] = 3;  // card 1: no ATR
        two[19] = 1;  // card 2: power down
        auto readSlots = [&](uint32_t peer, const vector<uint8_t> &body) {
            deliver(packet(1, 0, peer, 1, kUimPort, qmi(2, 17, 0x2f, body)));
        };
        const auto slotLines = [&] {
            unsigned n = 0;
            for (const auto &line : gLogs) if (line.rfind("THOR UIM V282:", 0) == 0) ++n;
            return n;
        };
        const unsigned before = slotLines();
        readSlots(0x40, tlv(2, u32(0)) + tlv(0x10, two));
        expect(slotLines() == before + 2, "report both slots on a valid reply");
        expect(gLogs[gLogs.size()-3].find("slot=1 state=2 card_error=3") != string::npos &&
               gLogs[gLogs.size()-2].find("slot=2 state=2 card_error=1") != string::npos,
               "preserve the independent card errors");
        readSlots(0x39, tlv(2, u32(0)) + tlv(0x10, two));
        readSlots(0x40, tlv(2, u32(0x340001)) + tlv(0x10, two));
        readSlots(0x40, tlv(2, u32(0)) + tlv(0x10, two) + vector<uint8_t>{1});
        two.pop_back();
        readSlots(0x40, tlv(2, u32(0)) + tlv(0x10, two));
        expect(slotLines() == before + 2, "ignore stale peers, errors and malformed slot replies");
    }

    {
        // An ISIM preceding the provisioned USIM has an unrelated PIN2.
        vector<uint8_t> payload{1,0,255,255,255,255,255,255,1, 1,4,0,6,0,2};
        const vector<uint8_t> isim{5,7,0,0,0,0,0, 0,3,3,10,4,0,4};
        const vector<uint8_t> usim{2,2,0,0,0,0,2,0xab,0xcd, 0,1,3,10,4,0,4};
        payload = payload + isim + usim;
        ThorUimStatus::Query result{};
        const auto parse = [&]() { return ThorUimStatus::cards(payload.data(), unsigned(payload.size()), result); };
        expect(parse() && result.slot[0].appIndex == 1 && result.slot[0].session == 0 &&
               string(ThorUimStatus::lockName(result.slot[0])) == "pin-required" &&
               result.slot[0].pinRetries == 3 && result.slot[0].pukRetries == 10,
               "PIN1 uses the selected USIM, skipping a variable AID and PIN2");
        payload[15 + isim.size() + 9] = 1;
        expect(parse() && result.slot[0].universal == 1 && result.slot[0].pinRetries == 0 &&
               result.slot[0].pukRetries == 6 && string(ThorUimStatus::lockName(result.slot[0])) == "puk-required",
               "UPIN replacement takes its state and retry counts from the card");
        payload[0] = payload[1] = 255;
        payload[15] = 1;
        expect(parse() && result.slot[0].appIndex == 255, "two unprovisioned candidates are ambiguous");
        payload[4] = 1; payload[5] = 0;
        expect(parse() && result.slot[0].session == 2, "secondary GW provisioning");
        for (unsigned cut = 0; cut < payload.size(); ++cut)
            expect(!ThorUimStatus::cards(payload.data(), cut, result) && result.slot[0].session == 2,
                   "truncation cannot publish partial state");
    }

    printf("[7] malformed input\n");
    const unsigned long requests = gReqs, locators = gPdmRequests;
    receive(nullptr, &chan, nullptr, 0);
    { const uint8_t four[4] = {1, 0, 0, 0}; receive(nullptr, &chan, four, 4); }
    { auto p = packet(1, 0, 0x41, 1, kRmtfsPort, {0, 1, 0, 1, 0, 40, 0}); receive(nullptr, &chan, p.data(), 9); }                 // 7 of 47 bytes
    { auto p = packet(1, 0, 0x30, 1, kPdmPort, {1, 1, 0, 0x21, 0, 0, 0}); receive(nullptr, &chan, p.data(), uint32_t(p.size())); }  // not a request
    { auto p = packet(1, 0, 0x41, 1, kRmtfsPort, {0, 9, 0, 3, 0, 3, 0, 1, 2}); receive(nullptr, &chan, p.data(), uint32_t(p.size())); }  // TLV past the end
    { auto p = packet(4, 0, kControl, 1, kControl, {4}); receive(nullptr, &chan, p.data(), uint32_t(p.size())); }                  // short NEW_SERVER
    pump();
    expect(gReqs == requests && gPdmRequests == locators && pending() == 0, "truncated packets and TLVs past the end change nothing");

    printf("[8] v264/v267: the kept modem is asked to go online until it is online, and its answers are read\n");
    {
        // How many of the packets sent go from our DMS port to the modem's DMS service.
        const auto dms = [&] { unsigned n = 0; for (const auto &p : gSent) n += p.srcPort == kDmsPort && p.dstNode == 0 && p.dstPort == 0x21; return n; };
        const auto asks = [&] { unsigned n = 0; for (const auto &p : gSent) n += p.srcPort == kDmsPort && p.body.size() == 12 && p.body[3] == 0x2e; return n; };
        const auto lines = [](const char *start) { unsigned n = 0; for (const auto &l : gLogs) n += l.rfind(start, 0) == 0; return n; };
        gKeep = true;
        gSent.clear();
        keep(1000);
        expect(gSent.size() == 1 && only().type == 1 && only().srcNode == 1 && only().srcPort == kDmsPort,
               "the first request of the kept modem goes from our DMS port to the modem's DMS service");
        if (gSent.size() == 1) {
            const auto &b = only().body;
            const uint8_t online[12] = {0, b[1], b[2], 0x2e, 0, 4, 0, 0x01, 0x01, 0x00, 0x00, 0};
            expect(b.size() == 12 && !memcmp(b.data(), online, 12),
                   "it is DMS Set Operating Mode: a seven-byte header with four bytes to follow, then TLV 1 one byte long, 0 (online)");
        }
        for (const auto &l : gLogs) if (l.rfind("THOR SERVE V267: dms set operating mode online sent", 0) == 0) printf("  %s", l.c_str());
        keep(1001);
        expect(gSent.size() == 1, "the request to go online is not repeated at once");
        keep(4000);
        expect(gSent.size() == 2 && gSent[1].srcPort == kDmsPort && gSent[1].body[3] == 0x2d && gSent[1].body.size() == 8 && gSent[1].body[5] == 0,
               "three seconds on, the mode is read (DMS Get Operating Mode, nothing to follow)");
        keep(9000);
        expect(dms() == 3 && asks() == 1, "five seconds after that read the mode is read again (the modem is not known to be online)");
        keep(10999);
        expect(dms() == 3, "the request to go online is not repeated before ten seconds have passed");
        keep(11000);
        expect(dms() == 4 && asks() == 2, "v267: ten seconds after the first ask the modem is asked to go online again (v264 asked once)");
        keep(16000);
        bool uim = false; for (const auto &p : gSent) uim |= p.srcPort == kUimPort && p.dstPort == 0x40 && p.body[3] == 0x2f;
        expect(uim, "fifteen seconds on, the SIM is asked (UIM Get Card Status)");
        keep(21000);
        bool nas = false; for (const auto &p : gSent) nas |= p.srcPort == kNasPort && p.dstPort == 3 && p.body[3] == 0x24;
        expect(nas, "twenty seconds on, the network is asked (NAS Get Serving System)");
        expect(!gOnlineSeen && gOnlineAsks == 3, "nothing was answered yet: the modem is not known to be online (three asks so far)");
        const unsigned modeLinesBefore = lines("THOR SERVE V267: dms answer msg=0x2d");
        // what the phone's modem answered to the one request of v265: QMI error 52
        deliver(packet(1, 0, 0x21, 1, kDmsPort, qmi(2, 1, 0x2e, tlv(2, u32(52u << 16)) + tlv(0x10, vector<uint8_t>{0x01, 0x02}))));
        expect(gDmsAnswered == 2 && !gOnlineSeen && gOnlineAsks == 3, "the answer to Set Operating Mode (no mode in it) does not make the modem online");
        deliver(packet(1, 0, 0x21, 1, kDmsPort, qmi(2, 2, 0x2d, tlv(2, u32(1)))));
        expect(!gOnlineSeen, "a failed Get Operating Mode does not either");
        deliver(packet(1, 0, 0x21, 1, kDmsPort, qmi(2, 2, 0x2d, tlv(2, u32(0)) + tlv(1, vector<uint8_t>{3}))));
        expect(!gOnlineSeen, "nor mode 3 (low power mode: what the modem is in before it is asked)");
        deliver(packet(1, 0, 0x21, 1, kDmsPort, qmi(2, 2, 0x2d, tlv(2, u32(0)) + tlv(1, vector<uint8_t>{3}))));
        if (lines("THOR SERVE V267: dms answer msg=0x2d") != modeLinesBefore + 2) for (const auto &l : gLogs) if (l.find("V267: dms answer") != string::npos) printf("  %s", l.c_str());
        expect(!gOnlineSeen && lines("THOR SERVE V267: dms answer msg=0x2d") == modeLinesBefore + 2, "an answer whose parameters did not change is not logged again");
        deliver(packet(1, 0, 0x21, 1, kDmsPort, qmi(2, 2, 0x2d, tlv(2, u32(0)) + tlv(1, vector<uint8_t>{0}))));
        expect(gDmsAnswered == 6 && gOnlineSeen, "the answer to Get Operating Mode with mode 0 does");
        deliver(packet(1, 0, 3, 1, kNasPort, qmi(2, 9, 0x24, tlv(2, u32(0)) + tlv(1, vector<uint8_t>{0, 1, 1, 1, 0}) + tlv(0x10, vector<uint8_t>{0x01, 0x02, 0x46, 0x32}))));
        expect(gNasAnswered == 1, "the network's answer is counted");
        bool hex = false, setLine = false, modeLine = false;
        for (const auto &l : gLogs) {
            hex |= l.find("THOR SERVE V264: nas answer msg=0x24 txn=9 result=0 error=0 parameters=22 shown=22 bytes="
                          "02 04 00 00 00 00 00 01 05 00 00 01 01 01 00 10 04 00 01 02 46 32") != string::npos;
            setLine |= l.find("THOR SERVE V267: dms answer msg=0x2e txn=1 result=0 error=52 parameters=12 shown=12 bytes="
                              "02 04 00 00 00 34 00 10 02 00 01 02 ") != string::npos;
            modeLine |= l.find("THOR SERVE V267: dms answer msg=0x2d txn=2 result=0 error=0 parameters=11 shown=11 bytes="
                               "02 04 00 00 00 00 00 01 01 00 03 ") != string::npos;
        }
        if (!(hex && setLine && modeLine)) for (const auto &l : gLogs) if (l.find("V267: dms answer") != string::npos || l.find("V264: nas answer") != string::npos) printf("  %s", l.c_str());
        expect(hex && setLine && modeLine,
               "they are logged as they came (the network's answer and the modem's refusals in hexadecimal, to decode offline)");
        {
            const auto fields = tlv(1, vector<uint8_t>{2,2,2,2,1,4});
            const auto result = tlv(2,u32(0));
            const auto txn = gNasTxn;
            const auto deadline = gNextNas;
            auto nasReply = [&](unsigned peer, unsigned id, const vector<uint8_t> &fields) {
                deliver(packet(1,0,peer,1,kNasPort,qmi(2,id,0x24,fields)));
            };
            nasPeer(3); gNasTxn=txn; gNasPending=true;
            nasReply(4,txn,result+fields); nasReply(3,txn+1,result+fields);
            expect(!gNasStatus.version && gNasPending, "another peer or transaction cannot publish serving state");
            nasReply(3,txn,result+fields+fields);
            nasReply(3,txn,result+tlv(1,vector<uint8_t>{2,2,2,2,1}));
            expect(!gNasStatus.version && gNasPending, "duplicate serving data and truncated interfaces are rejected");
            nasReply(3,txn,result+fields);
            expect(!gNasPending && gNasStatus.version && gNasStatus.registration==2 && gNasStatus.cs==2 && gNasStatus.ps==2,
                   "matched hardware reply publishes searching and both detached domains");
            nasReply(3,txn,result+tlv(1,vector<uint8_t>{1,1,1,2,0}));
            expect(gNasStatus.registration==2, "a duplicate response cannot replace an accepted one");
            nasPeer(4);
            expect(!gNasStatus.version && !gNasPending, "replacing the modem endpoint clears the published report");
            nasPeer(3); gNextNas = deadline;
        }
        gSent.clear(); keep(25000);
        expect(dms() == 1 && asks() == 0, "three seconds after the last ask the mode is read; the modem is online, so it is not asked again");
        gSent.clear(); keep(26000); keep(31000);
        expect(dms() == 0, "once the modem is online the mode is read only after a minute");
        gSent.clear(); keep(85000);
        expect(dms() == 1, "a minute after that read it is read again");
        gSent.clear(); keep(86000);
        expect(dms() == 0, "and not before the next minute");
        const vector<uint8_t> physical = {2, 2,0,0,0, 1,0,0,0, 1,2, 0x42,0x76, 1,0,0,0, 0,0,0,0, 0,0};
        ThorUimStatus::PhysicalSlots parsed{};
        expect(ThorUimStatus::physical(physical.data(), unsigned(physical.size()), parsed) && parsed.count == 2 &&
               parsed.slot[0].logical == 1 && parsed.slot[1].card == 1, "physical slot stride skips the variable card identifier");
        for (unsigned n = 0; n < physical.size(); ++n) {
            parsed.count = 99;
            expect(!ThorUimStatus::physical(physical.data(), n, parsed) && parsed.count == 99, "truncated slot list has no partial result");
        }
        auto credit = packet(1, kModem, 0x40, kApps, kUimPort, qmi(2, 19, 0x2f, tlv(2,u32(0))));
        credit[16] = 1;
        gSent.clear();
        chan.up = 0;
        receive(nullptr, &chan, credit.data(), uint32_t(credit.size()));
        receive(nullptr, &chan, credit.data(), uint32_t(credit.size()));
        flush();
        expect(gSent.empty(), "confirmation survives a temporarily unavailable transport");
        chan.up = 1;
        flush(); flush();
        const auto ack = only();
        expect(gSent.size() == 1 && ack.type == 7 && ack.srcPort == kUimPort && ack.dstPort == 0x40 &&
               ack.srcNode == kApps && ack.dstNode == kModem && ack.body.size() == 20 &&
               rd32(ack.body.data()) == 7 && rd32(ack.body.data()+4) == kApps &&
               rd32(ack.body.data()+8) == kUimPort, "confirmed data returns one QRTR RESUME_TX to the originating socket");
        gSent.clear(); credit[16] = 0; deliver(credit); flush();
        expect(gSent.empty(), "ordinary QMI data sends no transport confirmation");
        credit[16] = 1; credit[20] = 128; deliver(credit); flush();
        expect(gSent.empty(), "no confirmation for a truncated QRTR frame");
        auto changed = qmi(4, 0, 0x48, tlv(0x10, physical));
        deliver(packet(1, 0, 0x41, 1, kUimPort, changed));
        expect(!gUimRefresh, "ignore another service's indication");
        deliver(packet(1, 0, 0x40, 1, kUimPort, changed));
        expect(gUimRefresh, "a validated slot indication schedules a fresh read");
        gSent.clear(); keep(86500);
        expect(!gUimRefresh && gUimSlotPending && gNextCard == 116500, "refresh now and poll in thirty seconds");
        const auto before = gSent.size();
        deliver(packet(1, 0, 0x40, 1, kUimPort, changed)); keep(86600);
        expect(gSent.size() == before && gUimRefresh, "coalesce repeated notifications");
        deliver(packet(1, 0, 0x40, 1, kUimPort, qmi(2, gUimSlotTxn, 0x47, tlv(2, u32(0)) + tlv(0x10, physical))));
        expect(lines("THOR UIM V287: physical=") == 2 && !gUimSlotPending, "publish both physical mappings from the matching transaction");
        deliver(packet(1, 0, 0x40, 1, kUimPort, qmi(2, gUimRegisterTxn, 0x2e, tlv(2, u32(0)) + tlv(0x10, u32(0x11)))));
        expect(gUimEvents == 0x11 && !gUimRegisterPending, "registration records the modem's returned event mask");
        deliver(packet(1, 0, 0x21, 1, kDmsPort, qmi(2, 2, 0x2d, tlv(2, u32(0)) + tlv(1, vector<uint8_t>{3}))));
        expect(!gOnlineSeen, "a valid offline answer supersedes a previous online answer");
        deliver(packet(3, 0, kControl, 1, kControl, {}));
        expect(gByes == 1 && gOnlineAsks == 0 && !gOnlineSeen, "the modem's BYE is counted: the modem is to be asked again");
        deliver(packet(4, 0, kControl, 1, kControl, server(kDmsService, 1, 0, 0x21)));
        gSent.clear(); keep(200000);
        expect(gSent.size() == 1 && only().srcPort == kDmsPort && only().body[3] == 0x2e,
               "once its DMS service is advertised again, the modem is asked to go online again");
        deliver(packet(5, 0, kControl, 1, kControl, bytes((const uint32_t[]){4, kDmsService, 0, 0, 0x21}, 5)));
        expect(gDelServers == 1 && gDmsPeer == 0, "DEL_SERVER of the DMS service drops the port learned from it");
        gSent.clear(); keep(300000); keep(400000);
        bool nowhere = true; for (const auto &p : gSent) nowhere &= p.dstPort != 0;
        expect(!gUimPeer && !gNasPeer && !gUimEvents && gSent.empty() && nowhere,
               "BYE retired the old service endpoints and cleared the subscription");
        deliver(packet(4, 0, kControl, 1, kControl, server(kUimService, 1, 0, 0x40)));
        deliver(packet(4, 0, kControl, 1, kControl, server(kNasService, 1, 0, 3)));
        deliver(packet(4, 0, kControl, 1, kControl, server(kDmsService, 1, 0, 0x21)));
        gSent.clear();
        for (unsigned i = 0; i < 10; ++i) deliver(packet(2, 0, kControl, 0xffffffffu, kControl, hello));
        unsigned hellos = 0; for (const auto &p : gSent) hellos += p.type == 2;
        expect(gHellos == 10 && hellos == 4, "while the modem is kept, a HELLO that comes again is answered at most four times");
        // v267: a modem that never comes online is asked every ten seconds thirty times, then once a minute
        vector<uint64_t> at;
        gSent.clear();
        for (uint64_t t = 1000000; at.size() < 33 && t < 1420000; ++t) {
            keep(t);
            if (asks()) at.push_back(t);
            gSent.clear();
        }
        if (at.size() != 32 || at[1] - at[0] != 10000 || at[29] - at[28] != 10000 || at[30] - at[29] != 60000 || at[31] - at[30] != 60000) {
            printf("  asks=%u", unsigned(at.size())); for (const auto t : at) printf(" %llu", (unsigned long long)t); printf("\n");
        }
        expect(at.size() == 32 && at[1] - at[0] == 10000 && at[29] - at[28] == 10000 && at[30] - at[29] == 60000 && at[31] - at[30] == 60000,
               "a modem that does not come online is asked every ten seconds thirty times, then once a minute");
        gKeep = false;
        gSent.clear();
    }

    printf("[9] v274: the file service of the modem (TFTP over QRTR): the files of /readwrite are kept in memory and served\n");
    {
        const auto words = [&](vector<uint8_t> p, const std::initializer_list<const char *> list) {   // a request: its words, each closed
            for (const char *w : list) p.insert(p.end(), w, w + strlen(w) + 1);
            return p;
        };
        const auto ack = [&](unsigned block) { return vector<uint8_t>{0, 4, uint8_t(block >> 8), uint8_t(block)}; };
        const auto data = [&](unsigned block, const vector<uint8_t> &payload) {
            vector<uint8_t> d = {0, 3, uint8_t(block >> 8), uint8_t(block)};
            d.insert(d.end(), payload.begin(), payload.end());
            return d;
        };
        const auto text = [&](const char *s) { return vector<uint8_t>(s, s + strlen(s)); };
        const vector<uint8_t> refused = words({0, 5, 0, 1}, {"File unavailable"});
        // the body on the wire is the packet's, padded to four bytes
        const auto bodyIs = [&](const Sent &s, const vector<uint8_t> &want) {
            return s.body.size() >= want.size() && s.body.size() <= want.size() + 3 && equal(want.begin(), want.end(), s.body.begin());
        };
        const auto transferPort = [&](const Sent &s) { return s.srcPort >= kTftpTransfer && s.srcPort < kTftpTransfer + kTftpSessions; };
        const auto to = [&](uint32_t port) {          // the only packet sent: data of a transfer from one of their ports to the client's
            return gSent.size() == 1 && only().type == 1 && only().srcNode == 1 && transferPort(only()) && only().dstNode == 0 && only().dstPort == port;
        };
        const auto refusedWith = [&](uint32_t port, unsigned error) {   // a refusal: the error from a transfer's port, then the letting go of that port
            return gSent.size() == 2 && gSent[0].type == 1 && gSent[0].srcNode == 1 && transferPort(gSent[0]) && gSent[0].dstNode == 0 && gSent[0].dstPort == port &&
                   bodyIs(gSent[0], words({0, 5, 0, error}, {"File unavailable"})) && gSent[1].type == 6 && gSent[1].srcPort == kControl &&
                   gSent[1].dstNode == 0 && gSent[1].dstPort == kControl && rd32(&gSent[1].body[0]) == 6 && rd32(&gSent[1].body[8]) == gSent[0].srcPort;
        };
        const auto said = [&](const char *want) {     // the last line logged is this one
            const bool same = !gLogs.empty() && gLogs.back() == want;
            if (!same) printf("  said: %s", gLogs.empty() ? "(nothing)\n" : gLogs.back().c_str());
            return same;
        };
        // a packet that arrives without the pump that follows it in the harness's deliver() (in the driver the arrival is
        // the link's callback and the poll is the serve thread's): what is said at once is said here
        const auto arrive = [&](const vector<uint8_t> &q) { receive(nullptr, &chan, q.data(), uint32_t(q.size())); };
        // time passes until no transfer lives: everything said before is let go of
        const auto settle = [&]() {
            gSent.clear();
            for (unsigned i = 0; i < 200; ++i) {
                bool live = false;
                for (const auto &t : gTftp) live |= t.used;
                if (!live) return;
                gNow += 1000ull * 1000000ull;
                tftpPoll();
            }
            gSent.clear();
        };
        bool announced = false;
        for (const auto &l : gLogs) announced |= l == "THOR SERVE V274: tftp announced=1 service=4096 instance=1 port=0x4006 (served: files of /readwrite are kept in memory; /readonly is answered not found)\n";
        expect(announced, "the service is announced as served (the line of its announcement)");

        // the request of the modem on the first session of v273, 73 bytes: a write of the server-check file
        const vector<uint8_t> wrq = words({0, 2}, {"/readwrite/server_check.txt", "octet", "blksize", "7680", "timeoutms", "5000", "wsize", "10"});
        expect(wrq.size() == 73, "the request of the modem is rebuilt with its 73 bytes");
        gSent.clear();
        deliver(packet(1, 0, 0x20, 1, kTftpPort, wrq));
        expect(to(0x20) && only().srcPort == kTftpTransfer && bodyIs(only(), words({0, 6}, {"blksize", "512", "timeoutms", "5000", "wsize", "1"})),
               "a write request is answered from a port of the transfer with the options as they are taken (block 512: the block is not above 512; timeout 5000 ms; window 1)");
        expect(gTftpRequests == 1 && gTftpWrites == 1 && tftpFilesHeld() == 1 && gTftpHeld == 65536, "a file of the store is made for it (64 KiB)");
        expect(said("THOR SERVE V274: tftp request 1: a write of /readwrite/server_check.txt from 0:0x20 (73 bytes of request; options 0xb; block 512)\n"),
               "the request is said with its name, its port, its bytes and its options");
        gSent.clear();
        deliver(packet(1, 0, 0x20, 1, kTftpTransfer, data(1, text("test"))));
        expect(to(0x20) && bodyIs(only(), ack(1)), "its first block of four bytes is kept and acknowledged from the transfer's port");
        gSent.clear();
        deliver(packet(1, 0, 0x20, 1, kTftpTransfer, data(1, text("test"))));
        expect(to(0x20) && bodyIs(only(), ack(1)), "the same block again gets the same acknowledgement");
        expect(gTftpWriteDone == 1 && gTftpWriteBytes == 4, "one write of four bytes is complete");
        gSent.clear();
        tftpPoll();
        expect(gSent.empty(), "the finished write keeps its port a moment, for a repeat of its last block");
        gNow += 9900ull * 1000000ull;
        gSent.clear();
        tftpPoll();
        expect(gSent.empty(), "the moment is two timeouts of the transfer (ten seconds here)");
        gNow += 300ull * 1000000ull;
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && only().srcPort == kControl && only().dstNode == 0 && only().dstPort == kControl &&
               rd32(&only().body[0]) == 6 && rd32(&only().body[4]) == 1 && rd32(&only().body[8]) == kTftpTransfer && gTftpRetired == 1,
               "then DEL_CLIENT tells the modem the transfer's port is let go");
        expect(tftpFilesHeld() == 1 && gTftpHeld == 65536, "the file stays in the store");
        // the modem reads the file back from another port: the options, block 0 acknowledged, then the data
        gSent.clear();
        deliver(packet(1, 0, 0x21, 1, kTftpPort, words({0, 1}, {"/readwrite/server_check.txt", "octet", "blksize", "7680", "timeoutms", "5000"})));
        expect(to(0x21) && bodyIs(only(), words({0, 6}, {"blksize", "512", "timeoutms", "5000"})),
               "a read request is answered with the options; the data waits for the acknowledgement of block 0");
        gSent.clear();
        deliver(packet(1, 0, 0x21, 1, kTftpTransfer, ack(3)));
        expect(gSent.empty(), "an acknowledgement of a block that is not 0 brings nothing");
        deliver(packet(1, 0, 0x21, 1, kTftpTransfer, ack(0)));
        expect(to(0x21) && bodyIs(only(), data(1, text("test"))), "the acknowledgement of block 0 brings the first block: the four bytes");
        expect(gTftpReadDone == 0, "the read is not complete until the block is acknowledged");
        gSent.clear();
        deliver(packet(1, 0, 0x21, 1, kTftpTransfer, ack(1)));
        expect(gTftpReadDone == 1 && gTftpReadBytes == 4 && gSent.size() == 1 && only().type == 6,
               "a block shorter than the block size was the last one: the read is complete and the transfer let go at once");
        // a second file, 2500 bytes in five blocks (the last short), written with its size declared and read without options:
        // neither asks for a block size, so blocks are TFTP's 512 bytes
        vector<uint8_t> big(2500);
        for (unsigned i = 0; i < big.size(); ++i) big[i] = uint8_t(i * 7 + 3);
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpPort, words({0, 2}, {"/readwrite/nv_log.txt", "octet", "tsize", "2500"})));
        expect(to(0x22) && bodyIs(only(), words({0, 6}, {"tsize", "2500"})), "a write that declares its size is answered with it");
        bool blocks = true;
        for (unsigned block = 1; block <= 5; ++block) {
            const unsigned at = (block - 1) * 512, count = block < 5 ? 512 : 452;
            gSent.clear();
            deliver(packet(1, 0, 0x22, 1, kTftpTransfer, data(block, vector<uint8_t>(big.begin() + at, big.begin() + at + count))));
            if (!(to(0x22) && bodyIs(only(), ack(block)))) printf("  write, block %u: %zu packets\n", block, gSent.size());
            blocks &= to(0x22) && bodyIs(only(), ack(block));
        }
        expect(blocks, "the five blocks of the write (512 bytes four times, then 452) are acknowledged");
        expect(gTftpWriteDone == 2 && gTftpWriteBytes == 2504 && tftpFilesHeld() == 2 && gTftpHeld == 131072, "two files in the store, 2504 bytes written");
        // the write keeps its place four seconds (two timeouts of two seconds): the read takes the next port
        gSent.clear();
        deliver(packet(1, 0, 0x23, 1, kTftpPort, words({0, 1}, {"/readwrite/nv_log.txt", "octet"})));
        expect(to(0x23) && only().srcPort == kTftpTransfer + 1 && bodyIs(only(), data(1, vector<uint8_t>(big.begin(), big.begin() + 512))),
               "a read without options takes the next free port and begins with block 1 of 512 bytes at once");
        bool same = true;
        for (unsigned block = 1; block <= 4; ++block) {
            const unsigned at = block * 512, count = block < 4 ? 512 : 452;
            gSent.clear();
            deliver(packet(1, 0, 0x23, 1, kTftpTransfer + 1, ack(block)));
            same &= to(0x23) && bodyIs(only(), data(block + 1, vector<uint8_t>(big.begin() + at, big.begin() + at + count)));
        }
        expect(same, "each acknowledgement brings the next block, as it was written");
        gSent.clear();
        deliver(packet(1, 0, 0x23, 1, kTftpTransfer + 1, ack(5)));
        expect(gTftpReadDone == 2 && gTftpReadBytes == 2504 && gSent.size() == 1 && only().type == 6, "the last block acknowledged: 2504 bytes read in two files");
        // a read may be given a seek and a size to read: blocks from the fifth byte on, two of them
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, kTftpPort, words({0, 1}, {"/readwrite/nv_log.txt", "octet", "blksize", "600", "seek", "5", "rsize", "1000"})));
        expect(to(0x24) && bodyIs(only(), words({0, 6}, {"blksize", "512", "rsize", "1000", "seek", "5"})),
               "a read with a block size above 512, a place and a size to read is answered with them as taken (the block 512)");
        const uint32_t port24 = only().srcPort;
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(0)));
        const bool firstSought = to(0x24) && only().body[1] == 3 && only().body[3] == 1 && bodyIs(only(), data(1, vector<uint8_t>(big.begin() + 5, big.begin() + 517)));
        if (!firstSought) printf("  the sought read, first block: %zu packets\n", gSent.size());
        expect(firstSought, "the acknowledgement of block 0 brings the first block at once: the data begins at the fifth byte (512 of the thousand asked for)");
        const unsigned readDone24 = gTftpReadDone, retired24 = gTftpRetired;
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(1)));
        const bool lastSought = to(0x24) && only().body[1] == 3 && only().body[3] == 2 && bodyIs(only(), data(2, vector<uint8_t>(big.begin() + 517, big.begin() + 1005))) &&
                                gTftpReadDone == readDone24 && gTftpRetired == retired24;
        if (!lastSought) printf("  the sought read, last block: %zu packets\n", gSent.size());
        expect(lastSought, "and the acknowledgement of block 1 brings the last block at once (488 bytes); the read is not complete until it is acknowledged");
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(2)));
        const bool readEnded = gSent.size() == 1 && only().type == 6 && only().srcPort == kControl && rd32(&only().body[0]) == 6 && rd32(&only().body[4]) == 1 &&
                               rd32(&only().body[8]) == port24 && gTftpReadDone == readDone24 + 1 && gTftpRetired == retired24 + 1;
        expect(readEnded && gTftpReadBytes == 3504, "1000 bytes read: 3504 in three files' reads; the read is complete and its port let go in the same pump");
        gSent.clear();
        deliver(packet(1, 0, 0x24, 1, port24, ack(2)));
        expect(gSent.empty(), "and the last block's acknowledgement again answers nothing: the transfer is gone");
        // what is refused, and with which error: 1 not found, 2 outside the store, 4 not a request this service takes, 8 an option
        struct Refusal { const char *what; unsigned error; vector<uint8_t> request; };
        const vector<Refusal> refusals = {
            {"a file the store has not got", 1, words({0, 1}, {"/readwrite/nothing.txt", "octet"})},
            {"a file of the firmware: none is served yet", 1, words({0, 1}, {"/readonly/firmware/image/modem_pr/mcfg/configs/mcfg_sw/generic/ROW/Generic/ROW_generic.mcfg", "octet"})},
            {"the vendor's firmware directory", 1, words({0, 1}, {"/readonly/vendor/firmware_mnt/image/oem_sw/ROW/oem_sw.txt", "octet"})},
            {"a write under the firmware's directories", 2, words({0, 2}, {"/readonly/firmware/image/x", "octet"})},
            {"a name outside the store", 2, words({0, 1}, {"/etc/passwd", "octet"})},
            {"a name that climbs out of the store", 2, words({0, 2}, {"/readwrite/../x", "octet"})},
            {"a file under a directory the store has not got", 1, words({0, 1}, {"/readwrite/a/b", "octet"})},
            {"the directory itself", 2, words({0, 2}, {"/readwrite/", "octet"})},
            {"the store's parent", 2, words({0, 2}, {"/readwrite/.", "octet"})},
            {"a mode that is not octet", 4, words({0, 1}, {"/readwrite/server_check.txt", "netascii"})},
            {"a request without its mode", 4, vector<uint8_t>{0, 1, 'x', 0}},
            {"a block size under eight", 8, words({0, 1}, {"/readwrite/server_check.txt", "octet", "blksize", "7"})},
            {"a block size that is not a number", 8, words({0, 1}, {"/readwrite/server_check.txt", "octet", "blksize", "big"})},
            {"a window of none", 8, words({0, 2}, {"/readwrite/x.txt", "octet", "wsize", "0"})},
            {"an option given twice", 8, words({0, 1}, {"/readwrite/server_check.txt", "octet", "blksize", "512", "blksize", "1024"})},
            {"a size declared beyond a file of the store", 3, words({0, 2}, {"/readwrite/huge.txt", "octet", "tsize", "1000000"})},
            {"a place beyond the file", 2, words({0, 1}, {"/readwrite/server_check.txt", "octet", "seek", "1000"})},
        };
        unsigned errorsBefore = gTftpErrors;
        for (const auto &r : refusals) {
            gSent.clear();
            deliver(packet(1, 0, 0x30, 1, kTftpPort, r.request));
            if (!refusedWith(0x30, r.error)) {
                printf("  %s: %zu packets", r.what, gSent.size());
                for (const auto &q : gSent) {
                    printf(" [a %s of type %u from %u:%#x to %u:%#x, %zu bytes: %u %u %u %u]", q.type == 1 ? "packet" : "command", q.type, q.srcNode, q.srcPort,
                           q.dstNode, q.dstPort, q.body.size(), q.body.size() > 0 ? q.body[0] : 0, q.body.size() > 1 ? q.body[1] : 0,
                           q.body.size() > 2 ? q.body[2] : 0, q.body.size() > 3 ? q.body[3] : 0);
                }
                printf("\n");
            }
            expect(refusedWith(0x30, r.error), r.what);
            expect(gTftpErrors == errorsBefore + 1 && tftpFilesHeld() == 2 && gTftpHeld == 131072, "  counted, and nothing made for it");
            errorsBefore = gTftpErrors;
        }
        expect(true, "  and each refused transfer's port was let go by the poll of its own delivery");
        expect(gTftpFirmware == 3, "the three requests for files of the firmware are counted apart");
        expect(refusals.size() == 17 && gTftpHeld == 131072, "(seventeen kinds of refusal, and the store is as it was)");
        gSent.clear();
        deliver(packet(1, 0, 0x30, 1, kTftpPort, vector<uint8_t>{0}));
        deliver(packet(1, 0, 0x30, 1, kTftpPort, ack(1)));
        deliver(packet(1, 0, 0x30, 1, kTftpPort, data(1, text("x"))));
        expect(gSent.empty() && gTftpDropped == 3, "a byte, an acknowledgement and data on the service's port are dropped without an answer");
        // unknown options are ignored, and a request that ends with zero-filled bytes is whole
        gSent.clear();
        vector<uint8_t> padded = words({0, 1}, {"/readwrite/server_check.txt", "octet", "com.android.foo", "1", "blksize", "512"});
        padded.insert(padded.end(), 5, 0);
        deliver(packet(1, 0, 0x31, 1, kTftpPort, padded));
        expect(to(0x31) && bodyIs(only(), words({0, 6}, {"blksize", "512"})), "an option that is not known is left out of the answer, and zeros at the end are no option");
        gSent.clear();
        deliver(packet(1, 0, 0x31, 1, kTftpTransfer, ack(0)));
        deliver(packet(1, 0, 0x31, 1, kTftpTransfer, ack(1)));
        expect(gTftpReadDone == 3, "and the read goes through with a block of 512");
        // a packet of one client to the port of another transfer's client is not its transfer's
        gSent.clear();
        deliver(packet(1, 0, 0x9, 1, kTftpTransfer, words({0, 1}, {"/readwrite/server_check.txt", "octet"})));
        expect(gSent.empty(), "a request on a transfer's port is not a request");
        settle();
        const unsigned retiredQuiet = gTftpRetired, errorsQuiet = gTftpErrors;
        expect(true, "no transfer lives before what follows");
        // what is not answered goes again: four times after its timeout, then the transfer is let go
        gSent.clear();
        deliver(packet(1, 0, 0x32, 1, kTftpPort, words({0, 1}, {"/readwrite/nv_log.txt", "octet"})));
        expect(to(0x32), "a read begins");
        unsigned again = 0;
        for (unsigned i = 0; i < 5; ++i) {
            gSent.clear();
            gNow += 2100ull * 1000000ull;
            tftpPoll();
            again += gSent.size() == 1 && to(0x32) && only().body[1] == 3 && only().body[3] == 1;
            if (gSent.size() != 1) printf("  retransmission %u: %zu packets\n", i + 1, gSent.size());
        }
        expect(again == 4 && gTftpRetired == retiredQuiet + 1 && gTftpLastError == 10 && gTftpErrors == errorsQuiet + 1,
               "unacknowledged, the same block goes again after each timeout, four times; then the transfer is let go (error 10)");
        // a transfer that hears nothing for thirty seconds is let go (error 9), its timeout being the shorter
        gSent.clear();
        deliver(packet(1, 0, 0x33, 1, kTftpPort, words({0, 2}, {"/readwrite/nv_log.txt", "octet", "timeoutms", "20000"})));
        expect(to(0x33) && bodyIs(only(), words({0, 6}, {"timeoutms", "20000"})), "a write with a timeout of twenty seconds begins");
        gSent.clear();
        gNow += 31000ull * 1000000ull;
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpLastError == 9, "nothing for thirty seconds: it is let go (error 9)");
        // a timeout longer than that gives the transfer its life: it is asked again at its timeout, not let go before
        gSent.clear();
        deliver(packet(1, 0, 0x3a, 1, kTftpPort, words({0, 2}, {"/readwrite/nv_log.txt", "octet", "timeoutms", "60000"})));
        expect(to(0x3a) && bodyIs(only(), words({0, 6}, {"timeoutms", "60000"})), "a write with a timeout of sixty seconds begins");
        const unsigned retiredLong = gTftpRetired, errorsLong = gTftpErrors;
        bool patient = true;
        for (unsigned i = 0; i < 4; ++i) {
            gSent.clear();
            gNow += 61000ull * 1000000ull;
            tftpPoll();
            patient &= gSent.size() == 1 && to(0x3a) && bodyIs(only(), words({0, 6}, {"timeoutms", "60000"})) && gTftpRetired == retiredLong;
            if (gSent.size() != 1) printf("  the long timeout, ask %u: %zu packets\n", i + 2, gSent.size());
        }
        expect(patient, "at each of its four timeouts the options go again, and it is not let go before they are answered");
        gSent.clear();
        gNow += 61000ull * 1000000ull;
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpLastError == 10 && gTftpRetired == retiredLong + 1,
               "unanswered through its retries, it is let go in the end (error 10)");
        // the link cannot take a packet: it goes when it can, and each failure is counted
        const unsigned requestsAgain = gTftpRequests, readsAgain = gTftpReads, againBefore = gTftpAgain;
        gSent.clear();
        gAccept = false;
        deliver(packet(1, 0, 0x34, 1, kTftpPort, words({0, 1}, {"/readwrite/server_check.txt", "octet"})));
        tftpPoll(); tftpPoll(); tftpPoll();
        expect(gSent.empty() && gTftpAgain == againBefore + 5, "five attempts while the link cannot take a packet are counted (the first at the request itself)");
        gAccept = true;
        gSent.clear();
        tftpPoll();
        expect(to(0x34) && bodyIs(only(), data(1, text("test"))), "and it goes at once when the link can");
        // the same request again while the first answer is in flight: that answer goes again, and no second transfer begins
        gSent.clear();
        deliver(packet(1, 0, 0x34, 1, kTftpPort, words({0, 1}, {"/readwrite/server_check.txt", "octet"})));
        expect(to(0x34) && bodyIs(only(), data(1, text("test"))), "a request repeated gets the same answer again");
        expect(gTftpRequests == requestsAgain + 2 && gTftpReads == readsAgain + 1, "counted as a request, not as a read");
        // four transfers at once; the fifth has no place and is dropped
        gSent.clear();
        deliver(packet(1, 0, 0x35, 1, kTftpPort, words({0, 1}, {"/readwrite/nv_log.txt", "octet"})));
        deliver(packet(1, 0, 0x36, 1, kTftpPort, words({0, 1}, {"/readwrite/nv_log.txt", "octet"})));
        deliver(packet(1, 0, 0x37, 1, kTftpPort, words({0, 1}, {"/readwrite/nv_log.txt", "octet"})));
        expect(gSent.size() == 3, "three more transfers begin: four are in flight");
        const unsigned droppedBefore = gTftpDropped;
        gSent.clear();
        deliver(packet(1, 0, 0x38, 1, kTftpPort, words({0, 1}, {"/readwrite/nv_log.txt", "octet"})));
        expect(gSent.empty() && gTftpDropped == droppedBefore + 1, "the fifth finds no place: dropped, nothing answered");
        // a client may give up with an error of its own: the transfer of 0x35 is the second, on the second port
        gSent.clear();
        deliver(packet(1, 0, 0x35, 1, kTftpTransfer + 1, words({0, 5, 0, 0}, {"stopped"})));
        expect(gSent.size() == 1 && only().type == 6 && rd32(&only().body[8]) == kTftpTransfer + 1 && gTftpLastError == 5,
               "the client's error ends its transfer: no answer to it, and its port is let go");
        // the modem's node says good-bye (while the modem is kept): no transfer lives; the files stay
        gKeep = true;
        deliver(packet(3, 0, kControl, 1, kControl, bytes((const uint32_t[]){3, 0, 0, 0, 0}, 5)));
        gKeep = false;
        bool live = false;
        for (const auto &t : gTftp) live |= t.used;
        expect(!live && tftpFilesHeld() == 2 && gTftpHeld == 131072, "BYE: the transfers end and the files stay");
        gSent.clear();
        deliver(packet(1, 0, 0x34, 1, kTftpTransfer, ack(1)));
        expect(gSent.empty(), "and a packet to a transfer that was answers nothing");
        // the store holds eight files: six more go in, the seventh is refused (no room)
        unsigned made = 0;
        for (unsigned i = 1; i <= 7; ++i) {
            char name[48];
            snprintf(name, sizeof name, "/readwrite/f%u.txt", i);
            gSent.clear();
            deliver(packet(1, 0, 0x40 + i, 1, kTftpPort, words({0, 2}, {name, "octet"})));
            if (i < 7) {
                const bool began = to(0x40 + i) && bodyIs(only(), ack(0));
                if (!began) printf("  the write of file %u: %zu packets\n", i, gSent.size());
                const uint32_t port = began ? only().srcPort : 0;
                gSent.clear();
                deliver(packet(1, 0, 0x40 + i, 1, port, data(1, text("f"))));
                if (began && to(0x40 + i) && bodyIs(only(), ack(1))) ++made;
                settle();   // the finished write leaves after two timeouts (four seconds)
            } else {
                if (!refusedWith(0x40 + i, 2)) printf("  the ninth: %zu packets\n", gSent.size());
                expect(refusedWith(0x40 + i, 2), "the ninth file is refused: the store is full (error 2), and its port let go");
            }
        }
        expect(made == 6 && tftpFilesHeld() == 8 && gTftpHeld == 524288, "six more files made: eight, 512 KiB");
        settle();
        // a write past the end of its file is refused with error 3: sixty-five blocks of 1024 bytes into 64 KiB
        gSent.clear();
        deliver(packet(1, 0, 0x50, 1, kTftpPort, words({0, 2}, {"/readwrite/f1.txt", "octet", "blksize", "1024"})));
        expect(to(0x50) && bodyIs(only(), words({0, 6}, {"blksize", "512"})), "an existing file is written again, with a block size asked above 512 and taken as 512");
        const uint32_t port50 = only().srcPort;
        bool overflow = true;
        for (unsigned block = 1; block <= 129 && overflow; ++block) {
            gSent.clear();
            deliver(packet(1, 0, 0x50, 1, port50, data(block, vector<uint8_t>(512, uint8_t(block)))));
            if (block < 129) {
                if (!(to(0x50) && bodyIs(only(), ack(block)))) { printf("  block %u was not acknowledged\n", block); overflow = false; }
            } else {
                overflow = refusedWith(0x50, 3);
            }
        }
        expect(overflow, "the hundred and twenty-ninth block of 512 bytes is past the file: refused (error 3)");
        settle();
        // a write said its last word and keeps its place (two timeouts): its client asks for another file from the same
        // port; the answer goes first, from another port, and the finished transfer's port is let go after it (a repeat of
        // the old last block cannot then be taken for the new file's first)
        const unsigned retiredEnd = gTftpRetired, errorsEnd = gTftpErrors, writeDoneEnd = gTftpWriteDone;
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpPort, words({0, 2}, {"/readwrite/f2.txt", "octet"})));
        const uint32_t portFirst = to(0x22) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(portFirst != 0, "a write begins from the first transfer's port");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, portFirst, data(1, text("one"))));
        expect(to(0x22) && bodyIs(only(), ack(1)) && gTftpWriteDone == writeDoneEnd + 1 && gTftpRetired == retiredEnd,
               "and is complete with one block: its acknowledgement goes at once, and the finished transfer keeps its place");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, kTftpPort, words({0, 2}, {"/readwrite/f4.txt", "octet"})));
        const bool nextPort = gSent.size() == 2 && gSent[0].type == 1 && gSent[0].srcNode == 1 && gSent[0].srcPort != portFirst &&
                              transferPort(gSent[0]) && gSent[0].dstNode == 0 && gSent[0].dstPort == 0x22 && bodyIs(gSent[0], ack(0)) &&
                              gSent[1].type == 6 && gSent[1].srcPort == kControl && gSent[1].dstNode == 0 && gSent[1].dstPort == kControl &&
                              rd32(&gSent[1].body[0]) == 6 && rd32(&gSent[1].body[4]) == 1 && rd32(&gSent[1].body[8]) == portFirst &&
                              gTftpRetired == retiredEnd + 1;
        if (!nextPort) printf("  the same client's next file: %zu packets\n", gSent.size());
        expect(nextPort, "the same client asks for another file from the same port: its answer goes first, from another port, and the finished transfer's port is let go after it");
        const uint32_t portNext = gSent.size() > 0 ? gSent[0].srcPort : 0;
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, portFirst, data(1, text("one"))));
        expect(gSent.empty(), "a repeat of the old last block on the old port answers nothing");
        gSent.clear();
        deliver(packet(1, 0, 0x22, 1, portNext, data(1, text("three"))));
        expect(to(0x22) && bodyIs(only(), ack(1)) && gTftpWriteDone == writeDoneEnd + 2, "the new file takes its own first block, not the old one's last");
        // two clients may write one file at once, as tqftpserv lets them: the second is answered, not refused
        settle();
        expect(gTftpErrors == errorsEnd, "the finished transfers came to the end of their time without an error");
        gSent.clear();
        deliver(packet(1, 0, 0x2b, 1, kTftpPort, words({0, 2}, {"/readwrite/f3.txt", "octet"})));
        const uint32_t port2b = to(0x2b) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(port2b != 0, "a write begins");
        gSent.clear();
        deliver(packet(1, 0, 0x2c, 1, kTftpPort, words({0, 2}, {"/readwrite/f3.txt", "octet"})));
        expect(to(0x2c) && only().srcPort != port2b && bodyIs(only(), ack(0)) && gTftpErrors == errorsEnd,
               "a second client asks to write the same file while the first has not begun: it is answered from another port, not refused");
        settle();
        expect(gTftpErrors == errorsEnd + 2 && tftpFilesHeld() == 8 && gTftpHeld == 524288, "and the two unfinished writes are let go at the end of their time (two errors, no more); the store is as it were");
        // a write begins its file again, as tqftpserv's O_TRUNC does: f3.txt held a byte; the two writes that began and sent
        // nothing leave it empty, and a read of it is one empty block
        const unsigned readDoneEmpty = gTftpReadDone;
        gSent.clear();
        deliver(packet(1, 0, 0x2a, 1, kTftpPort, words({0, 1}, {"/readwrite/f3.txt", "octet"})));
        expect(to(0x2a) && bodyIs(only(), data(1, text(""))), "read back, the file that two begun writes left is empty: a write begins its file again, as tqftpserv's O_TRUNC does");
        expect(gSent.size() == 1 && gTftpReadDone == readDoneEmpty, "and the empty block is the read's first and last: it is not complete until it is acknowledged");
        gSent.clear();
        deliver(packet(1, 0, 0x2a, 1, kTftpTransfer, ack(1)));
        expect(gSent.size() == 1 && only().type == 6 && rd32(&only().body[8]) == kTftpTransfer && gTftpReadDone == readDoneEmpty + 1, "its acknowledgement completes the read and lets its port go");
        // what is said at once is said by the arrival itself, not by the poll after it; the letting go of a finished
        // transfer is the poll's.  (f2.txt holds three bytes here, f1.txt 64 KiB: its block k is 512 bytes of k)
        settle();
        const unsigned readDone25 = gTftpReadDone, retired25 = gTftpRetired;
        gSent.clear();
        arrive(packet(1, 0, 0x25, 1, kTftpPort, words({0, 1}, {"/readwrite/f2.txt", "octet"})));
        expect(to(0x25) && bodyIs(only(), data(1, text("one"))), "a read without options: its only block goes with the request's arrival, before any poll");
        const uint32_t port25 = gSent.size() == 1 ? only().srcPort : 0;
        gSent.clear();
        arrive(packet(1, 0, 0x25, 1, port25, ack(1)));
        expect(gSent.empty() && gTftpReadDone == readDone25 + 1 && gTftpRetired == retired25, "its acknowledgement completes the read at its arrival; the port waits for the poll");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && only().srcPort == kControl && rd32(&only().body[8]) == port25 && gTftpRetired == retired25 + 1,
               "and the poll lets the port go");
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, kTftpPort, words({0, 1}, {"/readwrite/f1.txt", "octet", "blksize", "512"})));
        expect(to(0x28) && bodyIs(only(), words({0, 6}, {"blksize", "512"})), "a read with options: they go with the request's arrival");
        const uint32_t port28 = gSent.size() == 1 ? only().srcPort : 0;
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, port28, ack(0)));
        expect(to(0x28) && bodyIs(only(), data(1, vector<uint8_t>(512, 1))), "and the first block with the acknowledgement of block 0");
        bool nextAtOnce = true;
        for (unsigned block = 1; block <= 3; ++block) {
            gSent.clear();
            arrive(packet(1, 0, 0x28, 1, port28, ack(block)));
            nextAtOnce &= to(0x28) && bodyIs(only(), data(block + 1, vector<uint8_t>(512, uint8_t(block + 1))));
        }
        expect(nextAtOnce && gTftpReadDone == readDone25 + 1, "and each next block with its acknowledgement's arrival (blocks 2 to 4 of a file of 128)");
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, port28, ack(4)));
        expect(to(0x28) && bodyIs(only(), data(5, vector<uint8_t>(512, 5))), "the acknowledgement of block 4 brings block 5, at its arrival");
        const unsigned bytesDup = gTftpReadBytes;
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, port28, ack(4)));
        expect(to(0x28) && bodyIs(only(), data(5, vector<uint8_t>(512, 5))) && gTftpReadBytes == bytesDup, "an acknowledgement that comes again brings the last block again, at once, and nothing is counted twice");
        const unsigned retired28 = gTftpRetired, errors28 = gTftpErrors;
        gSent.clear();
        arrive(packet(1, 0, 0x28, 1, port28, words({0, 5, 0, 0}, {"stopped"})));
        expect(gSent.empty() && gTftpRetired == retired28, "the client's error packet ends the read without an answer at its arrival; the port waits for the poll");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && rd32(&only().body[8]) == port28 && gTftpRetired == retired28 + 1 && gTftpErrors == errors28 + 1,
               "and the poll lets the port go (the client's error is counted)");
        const unsigned writeDone26 = gTftpWriteDone, retired26 = gTftpRetired, bytes26 = gTftpWriteBytes;
        gSent.clear();
        arrive(packet(1, 0, 0x26, 1, kTftpPort, words({0, 2}, {"/readwrite/f5.txt", "octet"})));
        expect(to(0x26) && bodyIs(only(), ack(0)), "a write without options: its first acknowledgement goes with the request's arrival");
        const uint32_t port26 = gSent.size() == 1 ? only().srcPort : 0;
        bool ackAtOnce = true;
        for (unsigned block = 1; block <= 2; ++block) {
            gSent.clear();
            arrive(packet(1, 0, 0x26, 1, port26, data(block, vector<uint8_t>(big.begin() + (block - 1) * 512, big.begin() + block * 512))));
            ackAtOnce &= to(0x26) && bodyIs(only(), ack(block));
        }
        expect(ackAtOnce && gTftpWriteDone == writeDone26 && gTftpWriteBytes == bytes26 + 1024, "and each of its blocks is acknowledged at its arrival");
        gSent.clear();
        arrive(packet(1, 0, 0x26, 1, port26, data(2, vector<uint8_t>(big.begin() + 512, big.begin() + 1024))));
        expect(to(0x26) && bodyIs(only(), ack(2)) && gTftpWriteBytes == bytes26 + 1024, "a block that comes again is acknowledged again, at its arrival, and counted once");
        gSent.clear();
        arrive(packet(1, 0, 0x26, 1, port26, data(3, text("end"))));
        expect(to(0x26) && bodyIs(only(), ack(3)) && gTftpWriteDone == writeDone26 + 1 && gTftpRetired == retired26,
               "a short block ends the write: acknowledged at its arrival, and its port waits for its time");
        gSent.clear();
        arrive(packet(1, 0, 0x26, 1, port26, data(3, text("end"))));
        expect(to(0x26) && bodyIs(only(), ack(3)) && gTftpWriteBytes == bytes26 + 1027, "its last block coming again is answered again at its arrival, and counted once");
        gSent.clear();
        tftpPoll();
        expect(gSent.empty() && gTftpRetired == retired26, "a poll does not let a finished write go before its time");
        // a file written again holds the new write only: f1.txt held 64 KiB; after three bytes it holds three
        gSent.clear();
        arrive(packet(1, 0, 0x2e, 1, kTftpPort, words({0, 2}, {"/readwrite/f1.txt", "octet"})));
        const uint32_t port2e = to(0x2e) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(port2e != 0, "a write of the file that held 64 KiB begins");
        gSent.clear();
        arrive(packet(1, 0, 0x2e, 1, port2e, data(1, text("end"))));
        expect(to(0x2e) && bodyIs(only(), ack(1)), "and ends with three bytes");
        gSent.clear();
        arrive(packet(1, 0, 0x2f, 1, kTftpPort, words({0, 1}, {"/readwrite/f1.txt", "octet"})));
        expect(to(0x2f) && bodyIs(only(), data(1, text("end"))), "read back, the file holds the new write's three bytes, and nothing of the 64 KiB it held before");
        // the same request again while its transfer lives: the answer goes again at its arrival, and no second read begins
        const unsigned requestsAgain0 = gTftpRequests, readsAgain0 = gTftpReads;
        gSent.clear();
        arrive(packet(1, 0, 0x29, 1, kTftpPort, words({0, 1}, {"/readwrite/f2.txt", "octet", "blksize", "512"})));
        expect(to(0x29) && bodyIs(only(), words({0, 6}, {"blksize", "512"})), "a read with options begins");
        const uint32_t port29 = gSent.size() == 1 ? only().srcPort : 0;
        gSent.clear();
        arrive(packet(1, 0, 0x29, 1, kTftpPort, words({0, 1}, {"/readwrite/f2.txt", "octet", "blksize", "512"})));
        expect(to(0x29) && only().srcPort == port29 && bodyIs(only(), words({0, 6}, {"blksize", "512"})) && gTftpRequests == requestsAgain0 + 2 && gTftpReads == readsAgain0 + 1,
               "the same request again while its first answer is unacknowledged: that answer goes again at its arrival, from the same port, and no second read is begun");
        const unsigned readDone29 = gTftpReadDone, retired29 = gTftpRetired;
        gSent.clear();
        arrive(packet(1, 0, 0x29, 1, port29, ack(0)));
        arrive(packet(1, 0, 0x29, 1, port29, ack(1)));
        expect(gSent.size() == 1 && to(0x29) && bodyIs(only(), data(1, text("one"))) && gTftpReadDone == readDone29 + 1 && gTftpRetired == retired29,
               "the acknowledgement of block 0 brings the block and that of the last block completes the read: one packet in all, and the port waits for the poll");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpRetired == retired29 + 1, "and the poll lets the port go");
        // a refusal goes with its request's arrival, and its port is let go by the poll after it
        const unsigned errorsRefused = gTftpErrors;
        gSent.clear();
        arrive(packet(1, 0, 0x27, 1, kTftpPort, words({0, 1}, {"/readwrite/nothing.txt", "octet"})));
        expect(to(0x27) && bodyIs(only(), words({0, 5, 0, 1}, {"File unavailable"})) && gTftpRetired == retired29 + 1 && gTftpErrors == errorsRefused + 1,
               "a request that is refused: its error goes with its arrival (counted), and its port waits for the poll");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpRetired == retired29 + 2, "and the poll after it lets that port go");
        gSent.clear();
        arrive(packet(1, 0, 0x2d, 1, kTftpPort, vector<uint8_t>{0, 1, 'x', 0}));
        expect(to(0x2d) && bodyIs(only(), words({0, 5, 0, 4}, {"File unavailable"})) && gTftpErrors == errorsRefused + 2, "a request without its mode: refused with error 4 at its arrival");
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpRetired == retired29 + 3, "and its port is let go by the poll");
        settle();
        // a finished write is not kept by its last block coming again: it is answered while its time runs (two timeouts
        // here: four seconds), and let go at the end of it all the same (a reading found that any packet gave a transfer
        // thirty seconds more, so a client could hold a place all day)
        settle();
        const unsigned retiredT1 = gTftpRetired;
        gSent.clear();
        deliver(packet(1, 0, 0x60, 1, kTftpPort, words({0, 2}, {"/readwrite/f6.txt", "octet"})));
        const uint32_t port60 = to(0x60) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(port60 != 0, "a write begins");
        gSent.clear();
        deliver(packet(1, 0, 0x60, 1, port60, data(1, text("end"))));
        expect(to(0x60) && bodyIs(only(), ack(1)) && gTftpRetired == retiredT1, "and ends with one short block");
        bool kept = true;
        for (unsigned i = 0; i < 3; ++i) {
            gNow += 1000ull * 1000000ull;
            gSent.clear();
            deliver(packet(1, 0, 0x60, 1, port60, data(1, text("end"))));
            kept &= to(0x60) && bodyIs(only(), ack(1)) && gTftpRetired == retiredT1;
        }
        expect(kept, "its last block coming again in the three seconds after is answered again, and the write keeps its place");
        gNow += 1500ull * 1000000ull;
        gSent.clear();
        tftpPoll();
        expect(gSent.size() == 1 && only().type == 6 && gTftpRetired == retiredT1 + 1, "and at the end of its four seconds its port is let go, the repeats notwithstanding");
        gSent.clear();
        deliver(packet(1, 0, 0x60, 1, port60, data(1, text("end"))));
        expect(gSent.empty(), "a repeat after that answers nothing");
        // a reader that acknowledges the block before the last again every five seconds gets that block again each time, and
        // the read is let go thirty seconds after the block that moved it
        gSent.clear();
        deliver(packet(1, 0, 0x61, 1, kTftpPort, words({0, 1}, {"/readwrite/f5.txt", "octet"})));
        const uint32_t port61 = to(0x61) && bodyIs(only(), data(1, vector<uint8_t>(big.begin(), big.begin() + 512))) ? only().srcPort : 0;
        expect(port61 != 0, "a read of a file of three blocks begins");
        gSent.clear();
        deliver(packet(1, 0, 0x61, 1, port61, ack(1)));
        expect(to(0x61) && bodyIs(only(), data(2, vector<uint8_t>(big.begin() + 512, big.begin() + 1024))), "its second block goes with the acknowledgement of the first");
        const unsigned errorsT2 = gTftpErrors, retiredT2 = gTftpRetired;
        bool again61 = true;
        for (unsigned i = 0; i < 5; ++i) {
            gNow += 5000ull * 1000000ull;
            gSent.clear();
            deliver(packet(1, 0, 0x61, 1, port61, ack(1)));
            again61 &= gSent.size() == 1 && to(0x61) && bodyIs(only(), data(2, vector<uint8_t>(big.begin() + 512, big.begin() + 1024)));
        }
        expect(again61 && gTftpErrors == errorsT2 && gTftpRetired == retiredT2, "an acknowledgement of the block before the last coming again every five seconds brings that block again each time, and moves nothing");
        gNow += 5500ull * 1000000ull;
        gSent.clear();
        deliver(packet(1, 0, 0x61, 1, port61, ack(1)));
        expect(gSent.size() == 2 && gSent[0].body[1] == 3 && gSent[1].type == 6 && gTftpErrors == errorsT2 + 1 && gTftpLastError == 9 && gTftpRetired == retiredT2 + 1,
               "and thirty seconds after the block that moved it the read is let go (error 9) though its client kept acknowledging");
        gSent.clear();
        deliver(packet(1, 0, 0x61, 1, port61, ack(1)));
        expect(gSent.empty(), "a packet to its port after that answers nothing");
        // a live write whose block comes again: our acknowledgement was not heard, and at most four repeats keep it
        const unsigned errorsT4 = gTftpErrors, retiredT4 = gTftpRetired;
        gSent.clear();
        deliver(packet(1, 0, 0x62, 1, kTftpPort, words({0, 2}, {"/readwrite/f6.txt", "octet"})));
        const uint32_t port62 = to(0x62) && bodyIs(only(), ack(0)) ? only().srcPort : 0;
        expect(port62 != 0, "another write begins");
        gSent.clear();
        deliver(packet(1, 0, 0x62, 1, port62, data(1, vector<uint8_t>(big.begin(), big.begin() + 512))));
        expect(to(0x62) && bodyIs(only(), ack(1)), "its first block is acknowledged");
        bool held = true;
        for (unsigned i = 1; i <= 9; ++i) {                 // the same block again at 5, 10, ... 45 s: answered, still there
            gNow += 5000ull * 1000000ull;
            gSent.clear();
            deliver(packet(1, 0, 0x62, 1, port62, data(1, vector<uint8_t>(big.begin(), big.begin() + 512))));
            held &= to(0x62) && bodyIs(only(), ack(1)) && gTftpRetired == retiredT4;
        }
        expect(held, "a live write whose one block comes again every five seconds is answered each time and keeps its place to the forty-fifth second");
        gNow += 5000ull * 1000000ull;
        gSent.clear();
        deliver(packet(1, 0, 0x62, 1, port62, data(1, vector<uint8_t>(big.begin(), big.begin() + 512))));
        expect(gSent.size() == 2 && bodyIs(gSent[0], ack(1)) && gSent[1].type == 6 && gTftpErrors == errorsT4 + 1 && gTftpLastError == 9 && gTftpRetired == retiredT4 + 1,
               "and at the fiftieth second (thirty after the fourth repeat, the last that kept it) it is let go (error 9)");
        gSent.clear();
        deliver(packet(1, 0, 0x62, 1, port62, data(1, vector<uint8_t>(big.begin(), big.begin() + 512))));
        expect(gSent.empty(), "a repeat after that answers nothing");
        // v280: the store's names may carry the directories the modem writes (on v277 it wrote /readwrite/ota_firewall/ruleset
        // and was refused); the path function takes the directory and refuses one that climbs out
        {
            char path[kTftpPath];
            expect(tftpPath("/readwrite/ota_firewall/ruleset", path, sizeof path) == 1 && !strcmp(path, "ota_firewall/ruleset"),
                   "a store name may have the directories the modem writes");
            expect(tftpPath("/readwrite/../x", path, sizeof path) == -1, "and one that climbs out is refused");
            expect(tftpPath("/readwrite/a//b", path, sizeof path) == -1, "and one with an empty segment");
        }
        // v279: /readonly/firmware/ is the modem's firmware volume, served whole from its storage (one file 1536 bytes of a
        // pattern, read through thor_modem_file_read; a seek, an rsize, a file that is not there and one too big for the cache)
        for (unsigned i = 0; i < sizeof gVolumeFile; ++i) gVolumeFile[i] = uint8_t(i * 3 + 7);
        settle();
        const unsigned readDoneV = gTftpReadDone;
        gSent.clear();
        deliver(packet(1, 0, 0x70, 1, kTftpPort, words({0, 1}, {"/readonly/firmware/image/modem_pr/mcfg/test.mcfg", "octet", "blksize", "512"})));
        expect(to(0x70) && bodyIs(only(), words({0, 6}, {"blksize", "512"})), "a file of the firmware volume is answered with the options");
        const uint32_t port70 = gSent.size() == 1 ? only().srcPort : 0;
        gSent.clear();
        deliver(packet(1, 0, 0x70, 1, port70, ack(0)));
        expect(to(0x70) && bodyIs(only(), data(1, vector<uint8_t>(gVolumeFile, gVolumeFile + 512))) && gVolumeReads >= 1,
               "and its first block comes from the storage driver");
        gSent.clear();
        deliver(packet(1, 0, 0x70, 1, port70, ack(1)));
        expect(to(0x70) && bodyIs(only(), data(2, vector<uint8_t>(gVolumeFile + 512, gVolumeFile + 1024))), "then the second block");
        gSent.clear();
        deliver(packet(1, 0, 0x70, 1, port70, ack(2)));
        expect(to(0x70) && bodyIs(only(), data(3, vector<uint8_t>(gVolumeFile + 1024, gVolumeFile + 1536))) && gTftpReadDone == readDoneV,
               "then the third block (the file is three blocks of 512 exactly)");
        gSent.clear();
        deliver(packet(1, 0, 0x70, 1, port70, ack(3)));
        expect(to(0x70) && only().body[1] == 3 && only().body[3] == 4 && only().body.size() == 4 && gTftpReadDone == readDoneV,
               "and a block of no bytes tells the reader the file has ended");
        gSent.clear();
        deliver(packet(1, 0, 0x70, 1, port70, ack(4)));
        expect(gSent.size() == 1 && only().type == 6 && gTftpReadDone == readDoneV + 1, "its acknowledgement completes the read, and its port is let go");
        // the same file from another port and with a seek: the cache serves it again without the storage
        const unsigned reads0 = gVolumeReads;
        gSent.clear();
        deliver(packet(1, 0, 0x71, 1, kTftpPort, words({0, 1}, {"/readonly/firmware/image/modem_pr/mcfg/test.mcfg", "octet", "seek", "1000"})));
        expect(to(0x71) && bodyIs(only(), words({0, 6}, {"seek", "1000"})), "a read of it again with a seek of a thousand is answered with the place");
        const uint32_t port71 = gSent.size() == 1 ? only().srcPort : 0;
        gSent.clear();
        deliver(packet(1, 0, 0x71, 1, port71, ack(0)));
        expect(to(0x71) && bodyIs(only(), data(1, vector<uint8_t>(gVolumeFile + 1000, gVolumeFile + 1512))) && gVolumeReads == reads0,
               "and its first block comes from the cache, and begins at the thousandth byte");
        // a file that is not there, and one larger than the cache takes
        const unsigned errors0 = gTftpErrors;
        gSent.clear();
        deliver(packet(1, 0, 0x72, 1, kTftpPort, words({0, 1}, {"/readonly/firmware/image/modem_pr/mcfg/none.mcfg", "octet"})));
        expect(refusedWith(0x72, 1), "a file that is not in the volume is refused (not found)");
        gSent.clear();
        deliver(packet(1, 0, 0x73, 1, kTftpPort, words({0, 1}, {"/readonly/firmware/image/modem_pr/mcfg/big.mcfg", "octet"})));
        expect(refusedWith(0x73, 1), "a file larger than the cache takes is refused");
        gSent.clear();
        deliver(packet(1, 0, 0x74, 1, kTftpPort, words({0, 2}, {"/readonly/firmware/image/modem_pr/mcfg/test.mcfg", "octet"})));
        expect(refusedWith(0x74, 2), "a write under the firmware's directories is refused");
        expect(gTftpErrors >= errors0 + 3 && gTftpFirmware >= 3, "and the three are counted, the firmware's apart");
        settle();
        // a line when anything changed, none when nothing did
        gSent.clear();
        const size_t lines = gLogs.size();
        tftpReport(555000);
        const bool once = gLogs.size() == lines + 1 && gLogs.back().size() > 60 && gLogs.back().compare(0, 42, "THOR SERVE V274: t=555000ms tftp requests=") == 0;
        if (!once && !gLogs.empty()) printf("  %s", gLogs.back().c_str());
        expect(once, "a line of the file service comes when anything changed");
        tftpReport(556000);
        expect(gLogs.size() == lines + 1, "and none when nothing did");
        tftpTeardown();
        expect(tftpFilesHeld() == 0 && gTftpHeld == 0, "the store is let go");
        gSent.clear();
    }

    {
        uimPeer(0x40);
        vector<uint8_t> card{0,0,255,255,255,255,255,255,1, 1,0,0,0,0,1,
                             2,2,0,0,0,0,0, 0,1,3,10,0,0,0};
        const auto body = tlv(2,u32(0)) + tlv(0x10,card);
        auto count = [] {
            unsigned lines = 0;
            for (const auto &l : gLogs) if (l.find("THOR UIM V288: slot=1 lock=pin-required") == 0) ++lines;
            return lines;
        };
        gUimCardPending = true; gUimCardTxn = 91;
        const auto before = count();
        qmiAnswer(kUimService, kModem, 0x40, qmi(2,90,0x2f,body).data(), unsigned(body.size()+7));
        expect(count() == before && gUimCardPending, "a delayed poll cannot restore an old SIM lock state");
        for (unsigned i = 0; i < 2; ++i)
            qmiAnswer(kUimService, kModem, 0x40, qmi(2,91,0x2f,body).data(), unsigned(body.size()+7));
        expect(count() == before + 1 && !gUimCardPending, "publish a correlated PIN state exactly once");
    }
    {
        gKeep = gOnlineSeen = true;
        gIpcrtr = &chan;
        chan.up = 1;
        uimPeer(0x40);
        vector<uint8_t> sim{255,255,255,255,255,255,255,255,2, 1,0,0,0,0,1,
                            2,1,0,0,0,0,7, 0xa0,0,0,0,0x87,0x10,2, 0,0,0,0,0,0,0,
                            2,0,0,0,3,0};
        vector<uint8_t> physical{2, 2,0,0,0,1,0,0,0,1,0, 1,0,0,0,0,0,0,0,0,0};
        auto answer = [&](uint16_t msg, uint16_t txn, const vector<uint8_t> &body) {
            deliver(packet(1,0,0x40,1,kUimPort,qmi(2,txn,msg,body)));
        };
        auto pair = [&](bool cardsFirst) {
            gUimCardTxn = ++gTxn; gUimSlotTxn = ++gTxn;
            gUimCardPending = gUimSlotPending = true;
            auto cards = [&]() { answer(0x2f,gUimCardTxn,tlv(2,u32(0))+tlv(0x10,sim)); };
            auto slots = [&]() { answer(0x47,gUimSlotTxn,tlv(2,u32(0))+tlv(0x10,physical)); };
            gSent.clear();
            if (cardsFirst) { cards(); slots(); } else { slots(); cards(); }
        };
        pair(true);
        const auto txn = gProvision.txn;
        auto body = qmi(0,txn,0x38,tlv(1,{0,1})+tlv(0x10,{1,7,0xa0,0,0,0,0x87,0x10,2}));
        body.resize((body.size()+3)&~size_t(3));
        expect(gProvision.pending && only().body == body && only().dstPort == 0x40 && only().srcPort == kUimPort,
               "v288 detected USIM plus confirmed mapping sends its AID in a primary GW activation");
        answer(0x38,txn-1,tlv(2,u32(0)));
        answer(0x38,txn,tlv(2,u32(0))+tlv(2,u32(0)));
        expect(gProvision.pending, "discard stale and malformed activation replies");
        answer(0x38,txn,tlv(2,u32(0)));
        expect(!gProvision.pending && gUimRefresh, "ACK schedules a real read of PIN and provisioning state");
        pair(false);
        expect(gSent.empty(), "duplicate detected status cannot retrigger early");
        gNow += 31000000000ull;
        sim[0] = 0; sim[1] = 0; sim[16] = 2;
        pair(false);
        expect(gSent.empty(), "provisioned app asking for PIN generates no request");
        sim[0] = sim[1] = 255; sim[16] = 1;
        physical[9] = 2; pair(false);
        expect(gSent.empty(), "do not activate on a mismatched physical slot");
        physical[9] = 1;
        sim[15] = 5; pair(false);
        expect(gSent.empty(), "ignore an ISIM instead of selecting it as USIM");
        sim[15] = 2;
        auto saved = sim;
        sim.erase(sim.begin()+22, sim.begin()+29);
        sim[21] = 0; pair(true);
        expect(gSent.empty(), "a missing AID cannot produce an activation");
        sim = saved;
        gAccept = false; pair(false); gAccept = true;
        expect(!gProvision.pending && !pending(), "apply backpressure without queueing a stale activation");
        pair(false);
        expect(gSent.size()==1 && gProvision.attempts[0]==2, "second response order works with fresh status");
        gNow += 31000000000ull; pair(true);
        expect(gSent.size()==1 && gProvision.attempts[0]==3, "lost replies retry on a fresh poll");
        gNow += 31000000000ull; pair(true);
        expect(gSent.empty(), "stop after three attempts on a continuously present card");
        physical[1]=1; pair(false); physical[1]=2;
        sim[0]=0; sim[1]=1;
        pair(false);
        expect(gSent.size()==1 && only().body[10]==2, "reinsertion restores budget and an occupied primary session is preserved");
        uimPeer(0x41);
        expect(!gProvision.pending && !gProvision.cards.statusValid && !gProvision.havePhysical,
               "endpoint replacement discards the old activation and both snapshots");
        expect(modemPollMs(15000,5000,true)==2 && modemPollMs(30000,2001,false)==10 &&
               modemPollMs(30000,2000,true)==10 && modemPollMs(30000,2001,true)==50,
               "retain fast startup and traffic cadence, then back off when settled and quiet");
        gRxCredit[0].pending = true;
        expect(modemPollMs(30000,3000,true)==10, "pending receive confirmation keeps the short interval");
        gRxCredit[0].pending = false;
    }
    {
        dmsPeer(0x35);
        observeDmsMode(0, false);
        gSent.clear();
        subscribeDmsMode(0);
        const uint16_t txn = gDmsEvents.txn;
        expect(gSent.size()==1 && only().body[3]==1 && only().body[7]==0x14 && only().body[10]==1,
               "subscribe to DMS Operating Mode Reporting");
        auto answer = [&](uint32_t peer, uint8_t kind, uint16_t tx, uint16_t msg, const vector<uint8_t> &fields) {
            deliver(packet(1,kModem,peer,1,kDmsPort,qmi(kind,tx,msg,fields)));
        };
        answer(0x35,2,txn+1,1,tlv(2,u32(0)));
        expect(gDmsEvents.pending && !gDmsEvents.enabled,"ignore an unrelated subscription acknowledgement");
        answer(0x35,2,txn,1,tlv(2,u32(0)));
        expect(gDmsEvents.enabled && !gDmsEvents.pending,"record accepted event reporting");
        gNextNas=90000;
        answer(0x34,4,0,1,tlv(0x14,{1}));
        answer(0x35,4,0,1,tlv(0x14,{1})+tlv(0x14,{0}));
        answer(0x35,4,0,1,tlv(0x14,{1,0}));
        answer(0x35,4,0,1,tlv(0x14,{0xff}));
        expect(gOnlineSeen && gNextNas==90000,"ignore other endpoints and malformed or repeated mode fields");
        answer(0x35,4,0,1,tlv(0x14,{1}));
        expect(!gOnlineSeen && gNextNas==0,"low power schedules a fresh NAS reading");
        answer(0x35,2,123,0x2d,tlv(2,u32(0))+tlv(1,{0}));
        expect(!gOnlineSeen,"delayed online poll cannot supersede a newer low-power event");
        gSent.clear();
        keep(120000);
        bool force=false;
        for (auto &p:gSent) force |= p.srcPort==kDmsPort && p.body[3]==0x2e;
        expect(!force && gDmsEvents.queryPending && gNextMode==180000,"no forced online or rapid polling in low power");
        gNextNas=200000;
        answer(0x35,4,0,1,tlv(0x14,{1}));
        expect(gNextNas==200000,"duplicate mode events do not cause NAS polling");
        answer(0x35,4,0,1,tlv(0x14,{0}));
        expect(gOnlineSeen && gNextNas==0,"a real return to online wakes the network query");
        dmsPeer(0x36); observeDmsMode(0,false);
        for (unsigned ms=0;ms<150000;ms+=1000) subscribeDmsMode(ms);
        expect(gDmsEvents.attempts==3 && !gDmsEvents.enabled,"unsupported event report has a bounded retry policy");
        dmsPeer(0);
        expect(!gDmsEvents.pending && gDmsEvents.wasOnline && !gOnlineSeen,"endpoint churn discards stale events and preserves the modem startup policy");
    }
    rfsTeardown();
    bool released = true; for (const auto &p : gParts) released &= !p.shadow && !p.open && !p.bytes;
    expect(released, "shadows released");
    printf(failures ? "FAILURES %d\n" : "ALL PASS\n", failures);
    return failures ? 1 : 0;
}
