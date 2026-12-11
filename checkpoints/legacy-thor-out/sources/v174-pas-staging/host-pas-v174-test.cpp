#include "QcomScm.h"
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

struct NativeAdrenoStatus {};
struct ThorPas4ScmResult {
    int64_t status;
    uint64_t value;
};
struct Answer {
    uint32_t function;
    uint32_t argument;
    ThorPas4ScmResult response;
};
static bool lockAllowed, locked, authenticated;
static size_t nextAnswer;
static std::vector<Answer> answers;
static std::vector<std::string> logs;
static const NativeAdrenoStatus status;

static const NativeAdrenoStatus *zapAuth()
{
    assert(!locked);
    return authenticated ? &status : nullptr;
}
static const NativeAdrenoStatus *(*pong_adreno_native_status)() = zapAuth;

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
static constexpr Answer zapNo = {0x42000207, 13, {0,0}};
static constexpr Answer initYes = {0x42000601, 0x02000201, {0,1}};
static constexpr Answer memYes = {0x42000601, 0x02000202, {0,1}};
static constexpr Answer authYes = {0x42000601, 0x02000205, {0,1}};
static constexpr Answer shutdownYes = {0x42000601, 0x02000206, {0,1}};

static void check(const char *name, bool auth, bool lock, std::vector<Answer> input,
    unsigned lines, const char *state)
{
    authenticated = auth;
    lockAllowed = lock;
    answers = input;
    nextAnswer = 0;
    logs.clear();
    thorPas4Probe();
    assert(!locked && nextAnswer == answers.size() && logs.size() == lines);
    assert(logs.back().find(state) != std::string::npos);
    for (const auto &line : logs) assert(line.find("unsupported") == std::string::npos);
    std::printf("PASS %s\n", name);
}

int main()
{
    const std::vector<Answer> all = {supportAvail, modemNo, zapNo, initYes, memYes, authYes, shutdownYes};
    assert(qcom_scm_args(1, QCOM_SCM_VAL, 0, 0) == 1);
    check("v173 target and authenticated control have clear support indicators", true, true, all, 8,
          "support-indicator=bit-clear pas13-control=authenticated-bit-clear methods=registered auth=not-attempted");
    check("clear control without runtime authentication witness", false, true, all, 8,
          "pas13-control=bit-clear-auth-unobserved methods=registered");
    pong_adreno_native_status = nullptr;
    check("optional graphics backend absent", true, true, all, 8,
          "pas13-control=bit-clear-auth-unobserved methods=registered");
    pong_adreno_native_status = zapAuth;
    check("support query unavailable leaves method registration observations independent", true, true,
          {{0x42000601,0x02000207,{0,0}}, initYes, memYes, authYes, shutdownYes}, 6,
          "support-indicator=unqueried pas13-control=unqueried methods=registered");
    check("secure waitqueue stops further SMCs", true, true,
          {supportAvail, modemNo, {0x42000207,13,{QCOM_SCM_WAITQ_SLEEP,1}}}, 4,
          "pas13-control=waitq-owner-missing methods=incomplete");
    check("wake state stops further methods", true, true,
          {supportAvail, modemNo, zapNo, {0x42000601,0x02000201,{QCOM_SCM_WAITQ_WAKE,1}}}, 5,
          "pas13-control=authenticated-bit-clear methods=incomplete");
    check("interruption exhaustion stops further SMCs", true, true,
          {supportAvail,{0x42000207,4,{QCOM_SCM_INTERRUPTED,0}}}, 3,
          "support-indicator=resume-budget-exhausted pas13-control=unqueried methods=incomplete");
    check("busy reply does not report PAS unsupported", true, true,
          {supportAvail,{0x42000207,4,{QCOM_SCM_V2_EBUSY,1}},zapNo,initYes,memYes,authYes,shutdownYes}, 8,
          "support-indicator=busy pas13-control=authenticated-bit-clear methods=registered");
    check("shutdown unavailable is incomplete", true, true,
          {supportAvail,modemNo,zapNo,initYes,memYes,authYes,{0x42000601,0x02000206,{0,0}}}, 8,
          "methods=incomplete auth=not-attempted");
    check("SCM lock rejected", true, false, {}, 1, "state=lock-unavailable");
}
