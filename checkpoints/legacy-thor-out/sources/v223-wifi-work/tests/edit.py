from pathlib import Path
work=Path(__file__).resolve().parents[1]
old=work.parent/'v222-unified'
p=Path('device/drivers/PongPower/ThorWifiPcie.h')
s=(old/p).read_text()
s=s.replace('template<class IO>\nResult exerciseHostBus(IO &io, bool parentReady)','template<class IO, class WhileClocked>\nResult exerciseHostBus(IO &io, bool parentReady, WhileClocked whileClocked)')
loc='if (r.runningGates == busMask) { r.state = "bus-clocked"; break; }'
assert s.count(loc)==1
s=s.replace(loc,'''if (r.runningGates == busMask) {
                            r.state = "bus-clocked";
                            if (!whileClocked()) {
                                // A child clock could still be enabled. Keep its supply.
                                r.state = "child-restore-failed";
                                r.finalGates = io.read(gateVote);
                                r.finalCollapse = io.read(collapseVote);
                                return r;
                            }
                            break;
                        }''')
point='} // namespace ThorWifiPcie'
s=s.replace(point,'''template<class IO>
Result exerciseHostBus(IO &io, bool parentReady)
{
    return exerciseHostBus(io, parentReady, [] { return true; });
}

// GCC_PCIE_0_CLKREF_EN (called pcie_0_ldo in the RC0 DT) is a dedicated
// clock branch. The separate RPMh XO parent must be acknowledged before use.
constexpr unsigned refBranch = 0x9c004;
struct Reference {
    const char *state = "bus-unavailable";
    uint32_t before = UINT32_MAX, active = UINT32_MAX, after = UINT32_MAX;
    uint32_t auxCmd = UINT32_MAX, auxCfg = UINT32_MAX, auxBranch = UINT32_MAX;
    uint32_t coreReset = UINT32_MAX, pipeMux = UINT32_MAX;
    bool owned = false, restored = false;
};

template<class IO>
bool exerciseReference(IO &io, Reference &r)
{
    r.auxCmd = io.read(0x7b064);
    r.auxCfg = io.read(0x7b068);
    r.auxBranch = io.read(0x7b034);
    r.coreReset = io.read(0x7b000);
    r.pipeMux = io.read(0x7b060);
    r.before = io.read(refBranch);
    if (r.before == UINT32_MAX) {
        r.state = "ref-unreadable";
        return true;
    }
    r.owned = !(r.before & 1U);
    if (r.owned) io.write(refBranch, r.before | 1U);
    r.state = "ref-timeout";
    for (unsigned i = 0; i < 200; ++i) {
        r.active = io.read(refBranch);
        if (r.active == UINT32_MAX || !(r.active & 1U)) {
            r.state = "ref-vote-unconfirmed";
            break;
        }
        if (!(r.active & clockOff)) {
            r.state = "ref-clocked";
            break;
        }
        io.delay(1);
    }
    if (!r.owned) {
        // We did not acquire the inherited gate and must never release it.
        r.after = io.read(refBranch);
        r.restored = r.after != UINT32_MAX && (r.after & 1U);
        return true;
    }
    uint32_t current = io.read(refBranch);
    if (current != UINT32_MAX && (current & 1U)) io.write(refBranch, current & ~1U);
    for (unsigned i = 0; i < 200; ++i) {
        r.after = io.read(refBranch);
        if (r.after != UINT32_MAX && !((r.after ^ r.before) & (clockOff | 1U))) {
            r.restored = true;
            return true;
        }
        io.delay(1);
    }
    return false;
}
''' + point)
(work/p).write_text(s)
p=Path('device/drivers/PongPower/PongPlatformResources.cpp')
s=(old/p).read_text().replace('ThorModemCmdDb modemArcInputs{};', '''ThorModemCmdDb modemArcInputs{};
bool wifiFirmwareVerified, wifiReferenceTried; // protected by powerLock''')
s=s.replace('extern "C" void pong_thor_wifi_pcie_host(void)\n{','''static void thorWifiHostClocks(bool firmwareReady)
{''',1)
s=s.replace('    initLock(&powerLock);\n    if (domainMap && voteMap && powerLock)', '''    auto *refMap = thorMapModemRange(0x19c000, 0x1000);
    initLock(&powerLock);
    if (domainMap && voteMap && powerLock)''',1)
s=s.replace('uintptr_t domainBase, voteBase;', 'uintptr_t domainBase, voteBase, refBase;')
s=s.replace('(offset >= 0x7b000 ? domainBase : voteBase)', '(offset == ThorWifiPcie::refBranch ? refBase : offset >= 0x7b000 ? domainBase : voteBase)')
s=s.replace('} io{domainMap->getVirtualAddress(), voteMap->getVirtualAddress()};', '''} io{domainMap->getVirtualAddress(), voteMap->getVirtualAddress(),
             refMap ? refMap->getVirtualAddress() : 0};''')
s=s.replace('''        const auto r = ThorWifiPcie::exerciseHostBus(io, ack != 0);
        IOLockUnlock(powerLock);
        IOLog("THOR WLAN V222:''','''        const auto *xo = modemArc.find(0x300b0);
        const uint32_t xoAck = xo && xo->known ? xo->ack : 0;
        wifiFirmwareVerified |= firmwareReady;
        const bool requestRef = wifiFirmwareVerified && !wifiReferenceTried && ack &&
            xoAck == 3 && modemArcInputs.version == 1 &&
            modemArcInputs.xo.address == 0x300b0 && modemArcInputs.xo.corner == 3;
        if (requestRef) wifiReferenceTried = true;
        ThorWifiPcie::Reference ref;
        ThorWifiPcie::Result r{};
        if (firmwareReady || requestRef) {
            r = ThorWifiPcie::exerciseHostBus(io, ack != 0, [&]() {
                if (!requestRef) return true;
                if (!refMap) { ref.state = "ref-map-unavailable"; return true; }
                return ThorWifiPcie::exerciseReference(io, ref);
            });
        }
        IOLockUnlock(powerLock);
        if (requestRef) {
            IOLog("THOR WLAN V223: pcie0=%s cx=%u xo=%u bus=%s running=0x%x "
                  "before=0x%x active=0x%x after=0x%x owned=%u ref_restored=%u "
                  "bus_restored=%u aux_cmd=0x%x aux_cfg=0x%x aux=0x%x core_reset=0x%x pipe_mux=0x%x\\n",
                  ref.state, ack, xoAck, r.state, r.runningGates, ref.before, ref.active,
                  ref.after, ref.owned, ref.restored, r.restored, ref.auxCmd, ref.auxCfg,
                  ref.auxBranch, ref.coreReset, ref.pipeMux);
        }
        if (firmwareReady) IOLog("THOR WLAN V222:''')
s=s.replace('''    } else {
        IOLog("THOR WLAN V222: pcie0=host-map-unavailable\\n");
    }
    if (voteMap)''','''    } else if (firmwareReady) {
        IOLog("THOR WLAN V222: pcie0=host-map-unavailable\\n");
    } else {
        IOLog("THOR WLAN V223: pcie0=host-map-unavailable\\n");
    }
    if (refMap) refMap->release();
    if (voteMap)''')
s=s.replace('''// A profile requesting ADSP firmware boot''','''extern "C" void pong_thor_wifi_pcie_host(void)
{
    thorWifiHostClocks(true);
}

// A profile requesting ADSP firmware boot''',1)
s=s.replace('if (!result && thorModemAcquireRails()) pong_thor_pas4_resources_ready();','''if (!result && thorModemAcquireRails()) {
        pong_thor_pas4_resources_ready();
        // The modem's own lifetime vote now supplies a known CXO parent.
        // Recheck it under the same lock as the WLAN lease and all RPMh writes.
        thorWifiHostClocks(false);
    }''')
assert 'refMap->release' in s and 'if (firmwareReady) IOLog("THOR WLAN V222:' in s
(work/p).write_text(s)

