from pathlib import Path
root=Path(__file__).resolve().parents[1]
d=root/'device/drivers/PongPower'
def edit(s,b,c):
    assert s.count(b)==1,b
    return s.replace(b,c)
p=d/'ThorModemCmdDb.h';s=p.read_text()
start=s.index('static ThorModemCmdStatus thorModemCmdDbRead(')
end=s.index('// HLOS voter',start)
tail=s[start:end]
k=tail.index('    ThorCmdDirectory directory{};')
prefix='''struct ThorCmdRailSpec {
    char name[8];
    uint16_t level;
    bool allowAbsentCorner;
};
template <size_t N>
static ThorModemCmdStatus thorCmdReadRails(const uint8_t *db, size_t bytes,
        const ThorCmdRailSpec (&specs)[N], ThorModemRail (&rails)[N])
{
'''
tail=prefix+tail[k:]
tail=tail.replace('    ThorModemRail rails[3]{};','    static_assert(N > 0 && N < 32, "rail mask size");')
tail=tail.replace('rail < sizeof(rails) / sizeof(rails[0])','rail < N')
tail=tail.replace('memcmp(entry, names[rail], sizeof(names[rail]))','memcmp(entry, specs[rail].name, sizeof(specs[rail].name))')
mark=tail.index('                // Cape')
endmark=tail.index('                    return kThorCmdCornerMissing;',mark)
tail=tail[:mark]+'''                const int corner = thorCmdCorner(db + start, size, specs[rail].level, highest);
                if (!specs[rail].allowAbsentCorner && corner < 0) {
'''+tail[endmark:]
tail=tail[:tail.index('    if (seen != 7)')]+'''    if (seen != (1U << N) - 1) return kThorCmdMissing;
    for (unsigned i = 0; i < N; ++i)
        for (unsigned j = 0; j < i; ++j)
            if (rails[i].address == rails[j].address) return kThorCmdDuplicate;
    return kThorCmdOk;
}

static ThorModemCmdStatus thorModemCmdDbRead(const uint8_t *db, size_t bytes, ThorModemCmdDb &out)
{
    // Cape's proxy domains request level 384. XO on is level 128.
    const ThorCmdRailSpec spec[] = {{"cx.lvl", 384, false}, {"mss.lvl", 384, false}, {"xo.lvl", 128, true}};
    ThorModemRail rails[3]{};
    const auto status = thorCmdReadRails(db, bytes, spec, rails);
    if (status == kThorCmdOk) out = {thorCmdLe32(db), rails[0], rails[1], rails[2]};
    return status;
}

'''
p.write_text(s[:start]+tail+s[end:])
p=d/'ThorModemArc.h';s=p.read_text()
s=edit(s,'Vote votes[3]','Vote votes[4]')
s=edit(s,'{0x300b0, 0, 0, false}};','''{0x300b0, 0, 0, false}, {0x30010, 0, 0, false}};
    // The fourth entry observes shared MXA writes. Modem admission and its
    // retained floors use only the three modem entries above.''')
p.write_text(s)
p=d/'ThorWifiPcie.h';s=p.read_text();i=s.index('template<class IO>\nbool exerciseReference')
s=s[:i]+'''// Thor's live RC0 requests 19.2 MHz. The GCC table provides this rate on
// BI_TCXO, with no fractional divider. Both bypass (HID 0) and HID 1 are 1:1.
// Only acquire the AP branch vote for an already configured source. Leave the
// shared RCG configuration, its other votes and external consumers intact.
constexpr unsigned auxCmd = 0x7b064, auxCfg = 0x7b068, auxCbcr = 0x7b034;
constexpr uint32_t auxVote = 1U << 3;
struct AuxClock {
    const char *state = "not-run";
    uint32_t source = UINT32_MAX, before = UINT32_MAX, active = UINT32_MAX;
    uint32_t root = UINT32_MAX, branch = UINT32_MAX, after = UINT32_MAX;
    bool owned = false, restored = false;
};
inline bool auxAtXoRate(uint32_t cmd, uint32_t cfg)
{
    // Reject UPDATE and dirty shadow registers while the active source is unknown.
    return cmd != UINT32_MAX && !(cmd & 0xf1U) && cfg != UINT32_MAX &&
           !(cfg & ((7U << 8) | (3U << 12))) && (cfg & 31U) <= 1;
}
template<class IO>
bool exerciseAux(IO &io, AuxClock &aux, bool railsReady)
{
    if (!railsReady) { aux.state = "rails-unconfirmed"; return true; }
    const uint32_t cmd = io.read(auxCmd);
    aux.source = io.read(auxCfg);
    if (!auxAtXoRate(cmd, aux.source)) { aux.state = "source-unconfirmed"; return true; }
    aux.before = io.read(gateVote);
    if (aux.before == UINT32_MAX || (aux.before & busMask) != busMask) {
        aux.state = "bus-vote-unconfirmed";
        return true;
    }
    aux.owned = !(aux.before & auxVote);
    if (aux.owned) io.write(gateVote, aux.before | auxVote);
    aux.state = "aux-timeout";
    for (unsigned i = 0; i < 200; ++i) {
        aux.active = io.read(gateVote);
        aux.root = io.read(auxCmd);
        aux.branch = io.read(auxCbcr);
        const uint32_t cfg = io.read(auxCfg);
        if (aux.active == UINT32_MAX || (aux.active & (busMask | auxVote)) != (busMask | auxVote)) {
            aux.state = "aux-vote-unconfirmed";
            break;
        }
        if (!auxAtXoRate(aux.root, cfg) || cfg != aux.source) {
            aux.state = "source-changed";
            break;
        }
        if (!(aux.branch & clockOff) && !(aux.root & clockOff)) {
            aux.state = "aux-clocked";
            break;
        }
        io.delay(1);
    }
    uint32_t gates = io.read(gateVote);
    if (aux.owned && gates != UINT32_MAX && (gates & auxVote))
        io.write(gateVote, gates & ~auxVote);
    aux.after = io.read(gateVote);
    aux.restored = aux.after != UINT32_MAX && !((aux.after ^ aux.before) & auxVote);
    // BRANCH_HALT_VOTED can stay running for a foreign voter. The AP bit
    // is our ownership boundary. On ambiguous release retain our parents.
    return !aux.owned || aux.restored;
}

template<class IO, class WhileReferenced>
bool exerciseReference(IO &io, Reference &r, WhileReferenced whileReferenced)
'''+s[s.index('{',i):]
s=edit(s,'            r.state = "ref-clocked";\n            break;', '''            r.state = "ref-clocked";
            if (!whileReferenced()) {
                r.after = io.read(refBranch);
                return false;
            }
            break;''')
s=edit(s,'} // namespace ThorWifiPcie','''template<class IO>
bool exerciseReference(IO &io, Reference &r)
{
    return exerciseReference(io, r, [] { return true; });
}
} // namespace ThorWifiPcie''');p.write_text(s)
p=d/'PongPlatformResources.cpp';s=p.read_text()
s=edit(s,'ThorWifiPcie::ReferenceHandoff wifiReference;', '''ThorModemRail wifiMx{}, wifiCx{}; // RC0's minimums from the live CMD DB
ThorWifiPcie::ReferenceHandoff wifiReference;''')
s=edit(s,'                        modemArcInputs = records;', '''                        modemArcInputs = records;
                        const ThorCmdRailSpec minimum[] = {{"mx.lvl", 256, false}, {"cx.lvl", 256, false}};
                        ThorModemRail supplies[2]{};
                        if (thorCmdReadRails(snapshot, kThorCmdDbBytes, minimum, supplies) == kThorCmdOk &&
                            records.version == 1 && supplies[0].address == 0x30010 && supplies[1].address == 0x30000) {
                            wifiMx = supplies[0]; wifiCx = supplies[1];
                        } else {
                            wifiMx = {}; wifiCx = {};
                        }''')
s=edit(s,'        ThorWifiPcie::Reference ref;', '''        ThorWifiPcie::Reference ref;
        ThorWifiPcie::AuxClock aux;
        const auto *mx = modemArc.find(0x30010);
        const uint32_t mxAck = mx && mx->known ? mx->ack : 0;
        const bool auxRailsReady = wifiMx.corner > 0 && wifiCx.corner > 0 &&
            mxAck >= (unsigned)wifiMx.corner && mxAck <= (unsigned)wifiMx.highest &&
            ack >= (unsigned)wifiCx.corner && ack <= (unsigned)wifiCx.highest;
        const int mxFloor = wifiMx.corner, cxFloor = wifiCx.corner;''')
s=edit(s,'return ThorWifiPcie::exerciseReference(io, ref);','''return ThorWifiPcie::exerciseReference(io, ref, [&]() {
                        return ThorWifiPcie::exerciseAux(io, aux, auxRailsReady);
                    });''')
s=edit(s,'                  ref.auxBranch, ref.coreReset, ref.pipeMux);','''                  ref.auxBranch, ref.coreReset, ref.pipeMux);
            IOLog("THOR WLAN V224: aux=%s mx=%u/%d cx=%u/%d cfg=%#x initial_vote=%#x "
                  "active_vote=%#x root=%#x cbcr=%#x final_vote=%#x owned=%u restored=%u\\n",
                  aux.state, mxAck, mxFloor, ack, cxFloor, aux.source, aux.before, aux.active,
                  aux.root, aux.branch, aux.after, aux.owned, aux.restored);''')
p.write_text(s)
