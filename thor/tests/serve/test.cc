// Host harness of ThorMssServe.inc's QRTR/QMI layer (the v237 intake's; the eighth group is v264's and v267's: the kept modem;
// the ninth (v273) the file service of the modem, a probe).
#define THOR_SERVE_HOST_TEST 1
#include "mock.h"
#include "QcomScm.h"
#include "QcomGlink.h"
#include "QcomSmem.h"
#include "ThorUimStatus.h"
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

static int failures = 0;
static void expect(bool ok, const char *what) { if (!ok) { ++failures; printf("  FAIL %s\n", what); } else printf("  ok   %s\n", what); }
static void deliver(const vector<uint8_t> &p) { receive(nullptr, &chan, p.data(), uint32_t(p.size())); pump(); }
static const Sent &only() { static Sent empty{}; return gSent.size() == 1 ? gSent[0] : empty; }

int main()
{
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
        gSent.clear(); keep(25000);
        expect(dms() == 1 && asks() == 0, "three seconds after the last ask the mode is read; the modem is online, so it is not asked again");
        gSent.clear(); keep(26000); keep(31000);
        expect(dms() == 0, "once the modem is online the mode is read only after a minute");
        gSent.clear(); keep(85000);
        expect(dms() == 1, "a minute after that read it is read again");
        gSent.clear(); keep(86000);
        expect(dms() == 0, "and not before the next minute");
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
        expect(gUimPeer == 0x40 && gNasPeer == 3 && gSent.size() == 4 && nowhere,
               "the SIM and the network are still asked twice in the time; nothing goes to port 0");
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

    printf("[9] v273: the file service of the modem (a probe: a request is said and refused)\n");
    {
        gSent.clear();
        vector<uint8_t> rrq = {0, 1};                       // a read request in TFTP's big-endian numbers
        const char *name = "mcfg_sw/oem_sw/Thor/test.mbn", *options = "octet";
        rrq.insert(rrq.end(), name, name + strlen(name) + 1);
        rrq.insert(rrq.end(), options, options + strlen(options) + 1);
        deliver(packet(1, 0, 0x77, 1, kTftpPort, rrq));
        const vector<uint8_t> want = {0, 5, 0, 1, 'n', 'o', 't', ' ', 's', 'e', 'r', 'v', 'e', 'd', 0};
        // the body is padded to four bytes on the wire: the packet ends with one zero more
        const auto same = [&](const Sent &s) {
            return s.body.size() == want.size() + 1 && equal(want.begin(), want.end(), s.body.begin()) && s.body.back() == 0;
        };
        expect(gSent.size() == 1 && only().type == 1 && only().srcNode == 1 && only().srcPort == kTftpPort && only().dstNode == 0 &&
               only().dstPort == 0x77 && same(only()),
               "a read request is refused from the file service's port with an error packet (file not found)");
        expect(gTftpRequests == 1 && gTftpLogged == 1, "the request is counted and said once");
        if (gLogs.empty() || gLogs.back() != "THOR SERVE V273: tftp request 1 opcode=1 from 0:0x77 bytes=37: mcfg_sw/oem_sw/Thor/test.mbn|octet|\n")
            printf("  said: %s\n", gLogs.empty() ? "(nothing)" : gLogs.back().c_str());
        expect(!gLogs.empty() && gLogs.back() == "THOR SERVE V273: tftp request 1 opcode=1 from 0:0x77 bytes=37: mcfg_sw/oem_sw/Thor/test.mbn|octet|\n",
               "the request is said with the file's name and its options (a closing zero as a bar)");
        gSent.clear();
        deliver(packet(1, 0, 0x77, 1, kTftpPort, vector<uint8_t>{0, 2, 'x', 0}));
        expect(gSent.size() == 1 && same(only()) && gTftpRequests == 2, "a write request is refused the same way");
        gSent.clear();
        deliver(packet(1, 0, 0x77, 1, kTftpPort, vector<uint8_t>{0, 4, 0, 1}));
        expect(gSent.empty() && gTftpRequests == 3, "an acknowledgement is counted and not answered");
        deliver(packet(1, 0, 0x77, 1, kTftpPort, vector<uint8_t>{0}));
        expect(gSent.empty() && gTftpRequests == 4, "a packet of one byte is counted and not answered");
        gSent.clear();
    }

    rfsTeardown();
    bool released = true; for (const auto &p : gParts) released &= !p.shadow && !p.open && !p.bytes;
    expect(released, "shadows released");
    printf(failures ? "FAILURES %d\n" : "ALL PASS\n", failures);
    return failures ? 1 : 0;
}
