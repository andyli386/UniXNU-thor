void thorPas4Probe()
{
    if (!pong_scm_call_lock()) {
        IOLog("THOR PAS4 V163: state=lock-unavailable\n");
        return;
    }
    const uint32_t supportFn = qcom_scm_fn(QCOM_SCM_SVC_PIL, QCOM_SCM_PAS_IS_SUPPORTED);
    /* INFO queries the SiP owner plus service/function identifier, excluding
     * the SMCCC width bit that belongs to the actual call. */
    const auto availability =
        thorPas4ScmQuery(qcom_scm_fn(QCOM_SCM_SVC_INFO, QCOM_SCM_INFO_IS_CALL_AVAIL),
            supportFn & ~QCOM_SCM_SMC64);
    const bool available = availability.status == 0 && availability.value != 0;
    ThorPas4ScmResult probe{};
    if (available) {
        probe = thorPas4ScmQuery(supportFn, 4);
    }
    pong_scm_call_unlock();

    IOLog("THOR PAS4 V163: phase=availability x0=%lld x1=%llu state=%s\n",
        static_cast<long long>(availability.status), static_cast<unsigned long long>(availability.value),
        availability.status ? "transport-error" : available ? "available" : "unavailable");
    if (available) {
        IOLog("THOR PAS4 V163: phase=support x0=%lld x1=%llu state=%s\n",
            static_cast<long long>(probe.status), static_cast<unsigned long long>(probe.value),
            probe.status ? "transport-error" : probe.value ? "supported" : "unsupported");
    }
}
