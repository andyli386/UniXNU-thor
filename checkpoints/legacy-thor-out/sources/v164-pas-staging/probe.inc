bool thorPasQueryTrue(ThorPas4ScmResult result)
{
    return result.status == 0 && result.value != 0;
}

const char *thorPasQueryState(ThorPas4ScmResult result, const char *yes, const char *no)
{
    return result.status ? "transport-error" : result.value ? yes : no;
}

void thorPas4Probe()
{
    if (!pong_scm_call_lock()) {
        IOLog("THOR PAS4 V163: state=lock-unavailable\n");
        return;
    }
    const auto pil = [](uint32_t cmd) { return qcom_scm_fn(QCOM_SCM_SVC_PIL, cmd); };
    const auto availableCall = [](uint32_t target) {
        /* INFO receives the SiP owner and service/function identifier. The
         * SMCCC width bit is used only for the actual call. */
        return thorPas4ScmQuery(qcom_scm_fn(QCOM_SCM_SVC_INFO, QCOM_SCM_INFO_IS_CALL_AVAIL),
            target & ~QCOM_SCM_SMC64);
    };
    const uint32_t supportFn = pil(QCOM_SCM_PAS_IS_SUPPORTED);
    const auto availability = availableCall(supportFn);
    const bool checkSupport = thorPasQueryTrue(availability);
    auto last = availability;
    ThorPas4ScmResult modem{}, zap{};
    bool zapChecked = false;
    if (checkSupport) {
        last = modem = thorPas4ScmQuery(supportFn, 4);
        /* Thor has already used PAS13 for Adreno ZAP by this preflight. Its
         * support bit is a control for the PAS_IS_SUPPORTED result on PAS4. */
        if (last.status != QCOM_SCM_INTERRUPTED) {
            last = zap = thorPas4ScmQuery(supportFn, 13);
            zapChecked = true;
        }
    }
    const uint32_t commands[] = {
        QCOM_SCM_PAS_INIT_IMAGE, QCOM_SCM_PAS_MEM_SETUP, QCOM_SCM_PAS_AUTH_AND_RESET
    };
    ThorPas4ScmResult commandResults[sizeof(commands) / sizeof(commands[0])]{};
    unsigned checked = 0;
    /* Query command registration only. If the call exhausted its resume
     * budget, leave the unfinished session without sending another SMC. */
    for (uint32_t cmd : commands) {
        if (last.status == QCOM_SCM_INTERRUPTED) {
            break;
        }
        last = commandResults[checked++] = availableCall(pil(cmd));
    }
    pong_scm_call_unlock();

    IOLog("THOR PAS4 V163: phase=availability x0=%lld x1=%llu state=%s\n",
        static_cast<long long>(availability.status), static_cast<unsigned long long>(availability.value),
        thorPasQueryState(availability, "available", "unavailable"));
    if (checkSupport) {
        IOLog("THOR PAS4 V163: phase=support x0=%lld x1=%llu state=%s\n",
            static_cast<long long>(modem.status), static_cast<unsigned long long>(modem.value),
            thorPasQueryState(modem, "supported", "unsupported"));
    }
    if (zapChecked) {
        IOLog("THOR PAS V164: phase=support-control pas=13 x0=%lld x1=%llu state=%s\n",
            static_cast<long long>(zap.status), static_cast<unsigned long long>(zap.value),
            thorPasQueryState(zap, "supported", "unsupported"));
    }
    for (unsigned i = 0; i < checked; ++i) {
        const auto result = commandResults[i];
        IOLog("THOR PAS V164: phase=method-availability svc=2 cmd=%u x0=%lld x1=%llu state=%s\n",
            commands[i], static_cast<long long>(result.status), static_cast<unsigned long long>(result.value),
            thorPasQueryState(result, "available", "unavailable"));
    }
}
