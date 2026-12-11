#include "QcomScm.h"
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <string>
#include <vector>

struct ThorPas4ScmResult {
    int64_t status;
    uint64_t value;
};
struct Answer {
    uint32_t function;
    uint32_t argument;
    ThorPas4ScmResult response;
};
static bool lockAllowed, locked;
static size_t nextAnswer;
static std::vector<Answer> answers;
static std::vector<std::string> logs;

static bool pong_scm_call_lock()
{
    assert(!locked);
    locked = lockAllowed;
    return locked;
}
static void pong_scm_call_unlock()
{
    assert(locked);
    locked = false;
}
static ThorPas4ScmResult thorPas4ScmQuery(uint32_t function, uint32_t argument)
{
    assert(locked && nextAnswer < answers.size());
    const Answer &answer = answers[nextAnswer++];
    assert(answer.function == function && answer.argument == argument);
    return answer.response;
}
static void IOLog(const char *format, ...)
{
    assert(!locked);
    char buffer[256];
    va_list ap;
    va_start(ap, format);
    const int len = vsnprintf(buffer, sizeof(buffer), format, ap);
    va_end(ap);
    assert(len >= 0 && static_cast<size_t>(len) < sizeof(buffer));
    logs.emplace_back(buffer);
}
#include "probe.inc"

static constexpr Answer supportAvail = {0x42000601, 0x02000207, {0,1}};
static constexpr Answer modemNo = {0x42000207, 4, {0,0}};
static constexpr Answer zapYes = {0x42000207, 13, {0,1}};
static constexpr Answer initYes = {0x42000601, 0x02000201, {0,1}};
static constexpr Answer memNo = {0x42000601, 0x02000202, {0,0}};
static constexpr Answer authErr = {0x42000601, 0x02000205, {-12,1}};

static constexpr const char *availability =
    "THOR PAS4 V163: phase=availability x0=0 x1=1 state=available\n";
static constexpr const char *modem =
    "THOR PAS4 V163: phase=support x0=0 x1=0 state=unsupported\n";
static constexpr const char *zap =
    "THOR PAS V164: phase=support-control pas=13 x0=0 x1=1 state=supported\n";
static constexpr const char *init =
    "THOR PAS V164: phase=method-availability svc=2 cmd=1 x0=0 x1=1 state=available\n";
static constexpr const char *mem =
    "THOR PAS V164: phase=method-availability svc=2 cmd=2 x0=0 x1=0 state=unavailable\n";
static constexpr const char *auth =
    "THOR PAS V164: phase=method-availability svc=2 cmd=5 x0=-12 x1=1 state=transport-error\n";

static void check(const char *name, bool lock, std::vector<Answer> input,
    std::vector<std::string> output)
{
    lockAllowed = lock;
    answers = input;
    nextAnswer = 0;
    logs.clear();
    thorPas4Probe();
    assert(!locked && nextAnswer == answers.size() && logs == output);
    std::printf("PASS %s\n", name);
}

int main()
{
    assert(qcom_scm_args(1, QCOM_SCM_VAL, 0, 0) == 1);
    check("full raw capability matrix", true, {supportAvail, modemNo, zapYes, initYes, memNo, authErr},
        {availability, modem, zap, init, mem, auth});
    check("unsupported support command leaves method INFO independent", true,
        {{0x42000601,0x02000207,{0,0}}, initYes, memNo, authErr},
        {"THOR PAS4 V163: phase=availability x0=0 x1=0 state=unavailable\n", init, mem, auth});
    check("INFO transport error suppresses target PAS_IS_SUPPORTED", true,
        {{0x42000601,0x02000207,{-12,1}}, initYes, memNo, authErr},
        {"THOR PAS4 V163: phase=availability x0=-12 x1=1 state=transport-error\n", init, mem, auth});
    check("initial interruption budget exhausted", true, {{0x42000601,0x02000207,{1,3}}},
        {"THOR PAS4 V163: phase=availability x0=1 x1=3 state=transport-error\n"});
    check("modem query interruption suppresses independent calls", true,
        {supportAvail,{0x42000207,4,{1,0}}},
        {availability,"THOR PAS4 V163: phase=support x0=1 x1=0 state=transport-error\n"});
    check("per-command interruption suppresses remaining calls", true,
        {supportAvail, modemNo, zapYes, initYes,{0x42000601,0x02000202,{1,0}}},
        {availability, modem, zap, init,
         "THOR PAS V164: phase=method-availability svc=2 cmd=2 x0=1 x1=0 state=transport-error\n"});
    check("SCM lock admission", false, {}, {"THOR PAS4 V163: state=lock-unavailable\n"});
}
