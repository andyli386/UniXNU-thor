#include "QcomScm.h"
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

struct ThorPas4ScmResult {
    int64_t status;
    uint64_t value;
};
static bool lockAllowed, locked;
static size_t nextAnswer;
static std::vector<ThorPas4ScmResult> answers;
static std::vector<std::string> logs;
static bool pong_scm_call_lock() {
    assert(!locked);
    locked = lockAllowed;
    return locked;
}
static void pong_scm_call_unlock() {
    assert(locked);
    locked = false;
}
static ThorPas4ScmResult thorPas4ScmQuery(uint32_t fn, uint32_t arg) {
    assert(locked);
    assert(nextAnswer < answers.size());
    if (nextAnswer == 0) {
        assert(fn == 0x42000601 && arg == 0x02000207);
    } else {
        assert(nextAnswer == 1);
        assert(fn == 0x42000207 && arg == 4);
    }
    return answers[nextAnswer++];
}
static void IOLog(const char *format, ...) {
    assert(!locked);
    char buf[256];
    va_list ap;
    va_start(ap, format);
    const int len = vsnprintf(buf, sizeof(buf), format, ap);
    va_end(ap);
    assert(len >= 0 && static_cast<size_t>(len) < sizeof(buf));
    logs.emplace_back(buf);
}
#include "probe.inc"

static void exercise(const char *name, bool lock, std::vector<ThorPas4ScmResult> values,
    std::vector<std::string> expected)
{
    lockAllowed = lock;
    answers = values;
    nextAnswer = 0;
    logs.clear();
    thorPas4Probe();
    if (logs != expected || locked || nextAnswer != answers.size()) {
        for (const auto &line : logs) std::fputs(line.c_str(), stderr);
        std::fprintf(stderr, "FAIL: %s\n", name);
        std::exit(1);
    }
    std::printf("PASS: %s\n", name);
}

int main() {
    assert(qcom_scm_args(1, QCOM_SCM_VAL, 0, 0) == 1);
    const char *avail = "THOR PAS4 V163: phase=availability x0=0 x1=1 state=available\n";
    exercise("lock failure", false, {}, {"THOR PAS4 V163: state=lock-unavailable\n"});
    exercise("availability transport error beats positive x1", true, {{-12,12}},
        {"THOR PAS4 V163: phase=availability x0=-12 x1=12 state=transport-error\n"});
    exercise("availability zero suppresses support call", true, {{0,0}},
        {"THOR PAS4 V163: phase=availability x0=0 x1=0 state=unavailable\n"});
    exercise("support yes", true, {{0,1},{0,1}},
        {avail, "THOR PAS4 V163: phase=support x0=0 x1=1 state=supported\n"});
    exercise("support no", true, {{0,1},{0,0}},
        {avail, "THOR PAS4 V163: phase=support x0=0 x1=0 state=unsupported\n"});
    exercise("support transport error beats positive x1", true, {{0,1},{-12,1}},
        {avail, "THOR PAS4 V163: phase=support x0=-12 x1=1 state=transport-error\n"});
    exercise("interrupted exhausted diagnostic", true, {{1,9}},
        {"THOR PAS4 V163: phase=availability x0=1 x1=9 state=transport-error\n"});
}
