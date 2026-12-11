from pathlib import Path
from difflib import unified_diff
from hashlib import sha256
import json

stage = Path(__file__).resolve().parent
base = stage.parent / "v162-switcher-rfs/device/drivers/PongPower"
names = ["QcomScm.h", "PongPlatformResources.cpp"]
before = {name: (base / name).read_text() for name in names}
after = before.copy()

def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"Expected exactly one occurrence: {old}")
    return text.replace(old, new)

old = after["QcomScm.h"]
old = replace_once(old, "#define QCOM_SCM_SVC_PIL 0x02u",
    """#define QCOM_SCM_SVC_PIL 0x02u
#define QCOM_SCM_SVC_INFO 0x06u
#define QCOM_SCM_INFO_IS_CALL_AVAIL 0x01u
#define QCOM_SCM_SMC64 (1u << 30)""")
after["QcomScm.h"] = replace_once(old, "return (1u << 30) /* SMC64 */ |", "return QCOM_SCM_SMC64 |")

probe = r'''
namespace {
struct ThorPas4ScmResult {
    int64_t status;
    uint64_t value;
};

/* Only one value argument is needed. Keep the Qualcomm A6 resume token
 * across an interrupted call and report other transport results directly. */
ThorPas4ScmResult thorPas4ScmQuery(uint32_t function, uint32_t argument)
{
    const uint64_t began = now();
    uint64_t next = function, session = 0;
    for (unsigned resumes = 0; ; ++resumes) {
        register uint64_t x0 __asm__("x0") = next;
        register uint64_t x1 __asm__("x1") = qcom_scm_args(1, QCOM_SCM_VAL, 0, 0);
        register uint64_t x2 __asm__("x2") = argument, x3 __asm__("x3") = 0;
        register uint64_t x4 __asm__("x4") = 0, x5 __asm__("x5") = 0;
        register uint64_t x6 __asm__("x6") = session, x7 __asm__("x7") = 0;
        __asm__ volatile("smc #0" : "+r"(x0), "+r"(x1), "+r"(x2), "+r"(x3),
            "+r"(x4), "+r"(x5), "+r"(x6), "+r"(x7)
            :: "x8", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16", "x17", "memory");
        if (x0 != QCOM_SCM_INTERRUPTED || resumes == 9999 || now() - began >= 1000) {
            return {static_cast<int64_t>(x0), x1};
        }
        next = QCOM_SCM_INTERRUPTED;
        session = x6;
    }
}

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
}
'''
old = after["PongPlatformResources.cpp"]
old = replace_once(old, '#include "PongPlatformResources.h"', '#include "PongPlatformResources.h"\n#include "QcomScm.h"')
old = replace_once(old, '\nextern "C" int pong_ufs_factory_nv', probe + '\nextern "C" int pong_ufs_factory_nv')
after["PongPlatformResources.cpp"] = replace_once(old,
    '        IOLog("THOR RMTFS V162: state=read-only-preflight-pass slots=%u\\n", complete);',
    '        IOLog("THOR RMTFS V162: state=read-only-preflight-pass slots=%u\\n", complete);\n        thorPas4Probe();')

diff = []
for name in names:
    for label, text in (("before", before[name]), ("after", after[name])):
        (stage / label).mkdir(exist_ok=True)
        (stage / label / name).write_text(text)
    diff.extend(unified_diff(before[name].splitlines(keepends=True), after[name].splitlines(keepends=True),
        fromfile="a/" + name, tofile="b/" + name))
(stage / "thor-v163-pas4-power.patch").write_text("".join(diff))
(stage / "source-sha256.json").write_text(json.dumps({
    name: sha256(before[name].encode()).hexdigest() for name in names}, indent=2) + "\n")
