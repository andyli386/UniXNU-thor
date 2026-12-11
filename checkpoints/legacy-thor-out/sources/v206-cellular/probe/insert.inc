static bool pasProbeRequested()
{
    IORegistryEntry *chosen = IORegistryEntry::fromPath("/chosen", gIODTPlane);
    auto p = chosen ? OSDynamicCast(OSData, chosen->getProperty("thor-pas4-probe")) : nullptr;
    uint32_t value = 0;
    if (p && p->getLength() == sizeof(value)) memcpy(&value,p->getBytesNoCopy(),sizeof(value));
    if (chosen) chosen->release();
    int arg = 0;
    if (PE_parse_boot_argn("pas4trial", &arg, sizeof(arg))) return arg == 1;
    return value == 1;
}

// No ownership is released after a failed or indeterminate secure call.
// The dedicated test image never restarts the remote or registers a consumer.
struct PasProbeOps {
    IOMemoryMap *smemMap, *mutexMap, *ipccMap;
    uint32_t stopOffset;

    bool changeStop(bool set) {
        QcomSmem smem{reinterpret_cast<volatile uint8_t *>(smemMap->getVirtualAddress()),0x200000};
        auto *mutex = reinterpret_cast<volatile uint32_t *>(mutexMap->getVirtualAddress());
        int rc = QcomSmemUnstable;
        if (pong_smem_lock(mutex)) {
            uint32_t word = 0;
            rc = set ? qcom_smem_mss_inbound(&smem,&word) : QcomSmemOk;
            if (!rc && set && (word & (QcomMssStopAck | QcomMssFatal))) rc = QcomSmemInvalidSignal;
            if (!rc) rc = qcom_smem_mss_owned_stop(&smem,&stopOffset,set ? 1 : 0);
            if (!rc) {
                auto *send = reinterpret_cast<volatile uint32_t *>(ipccMap->getVirtualAddress() + QCOM_IPCC_SEND);
                __asm__ volatile("dsb oshst" ::: "memory");
                *send = qcom_ipcc_id(2, QCOM_IPCC_SIGNAL_SMP2P);
                __asm__ volatile("dsb oshst" ::: "memory");
            }
            pong_smem_unlock(mutex);
        }
        IOLog("THOR PAS4 PROBE: stop=%s rc=%d\n",set?"assert":"clear",rc);
        return rc == QcomSmemOk;
    }
    bool authenticate() { return pasCommand(QCOM_SCM_PAS_AUTH_AND_RESET,ThorPas4::authAndReset(4)); }
    void observeReady() { (void)pasWaitReady(); }
    bool requestStop() { return changeStop(true); }
    bool clearStop() { return changeStop(false); }
    void waitStopAck() {
        uint64_t deadline = 0; clock_interval_to_deadline(5,NSEC_PER_SEC,&deadline);
        int host, remote; uint32_t stop, word;
        do {
            thorReadMssWords(smemMap,host,stop,remote,word);
            if (host != QcomSmemOk || !stop || remote != QcomSmemOk || (word & (QcomMssFatal|QcomMssStopAck))) break;
            IOSleep(20);
        } while (mach_absolute_time() < deadline);
        pasLogMss("probe-stop",host,stop,remote,word);
    }
    bool shutdown() {
        return pasCommand(QCOM_SCM_PAS_SHUTDOWN,{qcom_scm_fn(QCOM_SCM_SVC_PIL,QCOM_SCM_PAS_SHUTDOWN),
                         qcom_scm_args(1,QCOM_SCM_VAL,0,0),4,0,0});
    }
    bool loadOff() {
        constexpr char off[64] = "{class: image, res: load_state, name: modem, val: off}";
        bool published = false;
        auto failure = thorAossRequest(off, published);
        IOLog("THOR PAS4 PROBE: aoss-off=%s published=%u\n",failure ? failure : "acked",unsigned(published));
        return !failure && published;
    }
};

static void pasRunProbe()
{
    auto r = thorModemIccSnapshot();
    const auto offset = __atomic_load_n(&pasFreshStop,__ATOMIC_ACQUIRE);
    bool rails = false;
    if (powerLock) {
        IOLockLock(powerLock);
        rails = true;
        for (const auto &v : modemArc.votes)
            rails = rails && v.known && v.retainedFloor && v.ack >= v.retainedFloor;
        IOLockUnlock(powerLock);
    }
    const bool absent = r.diagnosticOnly && !r.authAllowed && r.baselineSources == 0 &&
                        !__atomic_load_n(&modemIccHeld,__ATOMIC_ACQUIRE);
    ThorPasProbe::Admission admission{true, bool(__atomic_load_n(&pasMethodsAvailable,__ATOMIC_ACQUIRE)), bool(offset),
        r.description == ThorIccDescriptionState::Complete && r.validatedPlans == 3, rails, absent};
    IOLog("THOR PAS4 PROBE: methods=%u fresh_stop=%u routes=%u rails=%u provider_absent=%u\n",
          unsigned(admission.methods),unsigned(admission.newOutbound),unsigned(admission.routes),unsigned(rails),unsigned(absent));
    if (!admission.allowed()) return;
    auto smem = thorMapModemRange(0x80900000,0x200000);
    auto mutex = smem ? thorMapModemRange(0x1f43000,0x1000) : nullptr;
    auto ipcc = mutex ? thorMapModemRange(0x0ed18000,0x1000) : nullptr;
    if (ipcc && pasCheckColdMss("probe-pre-auth")) {
        PasProbeOps ops{smem,mutex,ipcc,offset};
        auto outcome = ThorPasProbe::run(ops);
        IOLog("THOR PAS4 PROBE: final=%s rails=boot-retained carveout=boot-retained retry=none\n",
              outcome == ThorPasProbe::End::Stopped ? "shutdown-accepted-load-off" :
              outcome == ThorPasProbe::End::AuthUnknown ? "auth-not-confirmed" :
              outcome == ThorPasProbe::End::ShutdownUnknown ? "shutdown-not-confirmed" :
              outcome == ThorPasProbe::End::StopBitUnconfirmed ? "shutdown-accepted-stop-bit-unconfirmed" : "shutdown-accepted-load-off-unconfirmed");
    } else IOLog("THOR PAS4 PROBE: state=stop-transport-or-cold-owner-unavailable\n");
    if (ipcc) ipcc->release();
    if (mutex) mutex->release();
    if (smem) smem->release();
}
