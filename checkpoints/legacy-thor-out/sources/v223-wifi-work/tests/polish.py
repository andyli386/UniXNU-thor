from pathlib import Path
w=Path(__file__).resolve().parents[1]
p=w/'device/drivers/PongPower/ThorWifiPcie.h'
s=p.read_text()
point='constexpr unsigned refBranch = 0x9c004;'
s=s.replace(point,'''struct ReferenceHandoff {
    bool firmwareVerified = false, attempted = false;
    // Called under powerLock. Either the stock image or the shared parent
    // announcement can arrive first. An unknown XO vote does not enable this gate.
    bool claim(bool firmwareReady, uint32_t cx, uint32_t xo, bool stockXo)
    {
        firmwareVerified |= firmwareReady;
        if (!firmwareVerified || attempted || !cx || xo != 3 || !stockXo) return false;
        attempted = true;
        return true;
    }
};

'''+point)
p.write_text(s)
p=w/'device/drivers/PongPower/PongPlatformResources.cpp'
s=p.read_text().replace('bool wifiFirmwareVerified, wifiReferenceTried; // protected by powerLock','ThorWifiPcie::ReferenceHandoff wifiReference; // protected by powerLock')
start=s.index('        wifiFirmwareVerified |= firmwareReady;')
end=s.index('        IOLockUnlock(powerLock);',start)
s=s[:start]+'''        const bool requestRef = wifiReference.claim(firmwareReady, ack, xoAck,
            modemArcInputs.version == 1 && modemArcInputs.xo.address == 0x300b0 &&
            modemArcInputs.xo.corner == 3);
        ThorWifiPcie::Result bus{}, refBus{};
        if (firmwareReady) bus = ThorWifiPcie::exerciseHostBus(io, ack != 0);
        ThorWifiPcie::Reference ref;
        if (requestRef) {
            if (firmwareReady && !bus.restored) {
                ref.state = "prior-bus-unrestored";
                refBus = bus;
            } else if (!refMap) {
                ref.state = "ref-map-unavailable";
                refBus.state = "not-started";
            } else {
                refBus = ThorWifiPcie::exerciseHostBus(io, true, [&]() {
                    return ThorWifiPcie::exerciseReference(io, ref);
                });
            }
        }
''' +s[end:]
a=s.index('        if (requestRef) {\n            IOLog("THOR WLAN V223:')
b=s.index('        if (firmwareReady) IOLog',a)
c=s.index('    } else if (firmwareReady)',b)
ref=s[a:b].replace(' r.state, r.runningGates,',' refBus.state, refBus.runningGates,').replace(' ref.restored, r.restored,',' ref.restored, refBus.restored,')
old=s[b:c].replace('        if (firmwareReady) IOLog','        if (firmwareReady) {\n            IOLog').replace('r.state, ack, r.initialDomain, r.enabledDomain, r.initialCollapse','bus.state, ack, bus.initialDomain, bus.enabledDomain, bus.initialCollapse').replace('r.initialGates, r.ownsPower, r.ownedGates, r.runningGates','bus.initialGates, bus.ownsPower, bus.ownedGates, bus.runningGates').replace('r.finalCollapse, r.finalGates, r.restored);','bus.finalCollapse, bus.finalGates, bus.restored);\n        }')
s=s[:a]+old+ref+s[c:]
p.write_text(s)

