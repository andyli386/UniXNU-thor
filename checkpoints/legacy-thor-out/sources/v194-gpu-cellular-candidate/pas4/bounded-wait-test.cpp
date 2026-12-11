#include "ThorPas4Session.h"
#include <cassert>
#include <cstdio>
using namespace ThorPas4;
int main() {
    WakeQueues queues{};
    bool failed = false;
    unsigned sleeps = 0;
    const bool ok = waitForWake(queues, 55, failed, [&](bool timedOut) {
        ++sleeps;
        if (!timedOut) {
            failed = true; // models the v188 pasWait deadline branch
            return true;
        }
        assert(false && "bounded PAS4 wait must not sleep a second time");
        return true;
    });
    assert(!ok && failed && sleeps == 1);
    puts("PASS bounded PAS4 wait fails after one deadline");
}
