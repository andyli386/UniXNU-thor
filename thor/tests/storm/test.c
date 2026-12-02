// Host harness of the kernel's storm rules (bsd/kern/thor_storm.h, compiled on the phone in kern_exec.c; the calls that
// kern_exit.c and kern_exec.c make are made here by hand): the rule of v251 (four deaths by a crash signal within five
// seconds pause a process for 30 s, then longer) and the slow loop of v274 (eight ends within the first second of life,
// each within a minute of the one before, pause it for ten minutes).  Kernel types are stubbed (stub/), the clock is the
// test's, and the kernel's printf is collected.  The header is copied from the kernel's working copy at every run (run.sh).
#define ARM64_BOARD_CONFIG_PONG 1
#define DEVELOPMENT 1
#define THOR_STORM_DEFINE 1
#include "thor_storm.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>

static uint64_t gTicks;                    // one tick is one nanosecond here
unsigned storm_locks_taken;
static unsigned storm_locks_held;

uint64_t mach_absolute_time(void) { return gTicks; }
void absolutetime_to_nanoseconds(uint64_t ticks, uint64_t *nanoseconds) { *nanoseconds = ticks; }
void lck_mtx_lock(lck_mtx_t *mutex)
{
    if (mutex->held) {
        fprintf(stderr, "the storm's mutex is taken twice\n");
        exit(3);
    }
    mutex->held = 1;
    ++storm_locks_taken;
    ++storm_locks_held;
}
void lck_mtx_unlock(lck_mtx_t *mutex)
{
    if (!mutex->held) {
        fprintf(stderr, "the storm's mutex is let go unheld\n");
        exit(3);
    }
    mutex->held = 0;
    --storm_locks_held;
}

#define MOST 256
static char gLines[MOST][360];
static unsigned gLineCount;
int storm_printf(const char *format, ...)
{
    va_list list;
    va_start(list, format);
    if (gLineCount < MOST) {
        vsnprintf(gLines[gLineCount], sizeof gLines[0], format, list);
        const size_t n = strlen(gLines[gLineCount]);
        if (n && gLines[gLineCount][n - 1] == '\n') {
            gLines[gLineCount][n - 1] = 0;   // the kernel's line ends here
        }
    }
    ++gLineCount;
    va_end(list);
    return 0;
}

static int failures;
static void expect(bool ok, const char *what)
{
    if (!ok) {
        ++failures;
        fprintf(stdout, "  FAIL %s\n", what);
        if (gLineCount) {
            fprintf(stdout, "       last line: %s\n", gLines[(gLineCount - 1) < MOST ? gLineCount - 1 : MOST - 1]);
        }
    } else {
        fprintf(stdout, "  ok   %s\n", what);
    }
}

/* the clock, an end (life in milliseconds; how: 0 a clean exit, a signal number, or an exit of 128 or more), a death by
 * signal, a start */
static void at(double seconds) { gTicks = (uint64_t)(seconds * 1000000000.0 + 0.5); }
static void ended(const char *name, unsigned life_ms, int how) { thor_storm_quick(name, (uint64_t)life_ms * 1000000ull, how); }
static void died(const char *name, int signal) { thor_storm_death(name, signal); }
static bool blocked(const char *name) { return thor_storm_blocks(name, strlen(name)); }

static void reset(void)
{
    memset(thor_storms, 0, sizeof thor_storms);
    thor_storm_pausing = 0;
    gLineCount = 0;
    gTicks = 0;
}
static bool lineIs(unsigned n, const char *want) { return gLineCount > n && gLineCount <= MOST && !strcmp(gLines[n], want); }
static bool lastLine(const char *want) { return gLineCount > 0 && lineIs(gLineCount - 1, want); }
static unsigned countLine(const char *want)
{
    unsigned n = 0;
    for (unsigned i = 0; i < gLineCount && i < MOST; ++i) n += !strcmp(gLines[i], want);
    return n;
}
static unsigned records(void)
{
    unsigned n = 0;
    for (unsigned i = 0; i < THOR_STORM_SLOTS; ++i) n += thor_storms[i].name[0] != 0;
    return n;
}
static unsigned linesWith(const char *begin)
{
    unsigned n = 0;
    const size_t length = strlen(begin);
    for (unsigned i = 0; i < gLineCount && i < MOST; ++i) n += !strncmp(gLines[i], begin, length);
    return n;
}
static bool has(const char *name)
{
    for (unsigned i = 0; i < THOR_STORM_SLOTS; ++i) {
        if (!strcmp(thor_storms[i].name, name)) {
            return true;
        }
    }
    return false;
}
static unsigned pausedRecords(void)
{
    unsigned n = 0;
    for (unsigned i = 0; i < THOR_STORM_SLOTS; ++i) n += thor_storms[i].name[0] && thor_storms[i].paused;
    return n;
}

int main(void)
{
    fprintf(stdout, "[1] v274: the slow loop as the phone showed it (MessagesBlastDoorService every ten seconds, ended in 65 ms)\n");
    reset();
    bool quiet = true;
    for (unsigned i = 1; i <= 7; ++i) {
        at(10.0 * i);
        ended("MessagesBlastDoo", 65, 134);
        quiet &= !blocked("MessagesBlastDoo");
    }
    expect(quiet && gLineCount == 0, "seven ends are not enough: it is started again, and nothing is said");
    at(80.0);
    ended("MessagesBlastDoo", 65, 134);
    expect(pausedRecords() == 1 && thor_storm_pausing == 1, "the eighth end, within a minute of the seventh, pauses it");
    expect(lastLine("THOR STORM V274: MessagesBlastDoo ended at once 8 times, each within a minute of the one before (the last one after "
                    "65 ms of life, by 134): not started for 600 s (pause 1 of this boot)"), "and says so in one line");
    expect(blocked("MessagesBlastDoo"), "its next start is refused");
    expect(lastLine("THOR STORM V251: MessagesBlastDoo not started (pause 1: 1 refusals so far)"), "the first refusal is said");
    bool same = true;
    for (unsigned i = 2; i <= 63; ++i) same &= blocked("MessagesBlastDoo");
    expect(same && gLineCount == 2, "the next sixty-two refusals say nothing");
    expect(blocked("MessagesBlastDoo") && lastLine("THOR STORM V251: MessagesBlastDoo not started (pause 1: 64 refusals so far)"),
           "and the sixty-fourth is said");
    at(679.9);
    expect(blocked("MessagesBlastDoo"), "still refused a tenth of a second before its ten minutes are over");
    at(680.1);
    expect(!blocked("MessagesBlastDoo") && thor_storm_pausing == 0, "and started again when they are over");
    const unsigned locks = storm_locks_taken;
    expect(!blocked("Another") && storm_locks_taken == locks, "with nothing paused a start asks no lock");
    bool again = true;
    for (unsigned i = 1; i <= 8; ++i) {
        at(700.0 + 10.0 * i);
        ended("MessagesBlastDoo", 65, 134);
        again &= blocked("MessagesBlastDoo") == (i == 8);
    }
    expect(again && countLine("THOR STORM V274: MessagesBlastDoo ended at once 8 times, each within a minute of the one before (the last one after "
                              "65 ms of life, by 134): not started for 600 s (pause 2 of this boot)") == 1, "and the next eight ends pause it again (pause 2)");

    fprintf(stdout, "[2] what is not an end at once\n");
    reset();
    for (unsigned i = 1; i <= 30; ++i) {
        at(10.0 * i);
        ended("fairplayd.A2", 40, 0);
    }
    expect(!blocked("fairplayd.A2") && !has("fairplayd.A2"), "a helper that leaves with an exit of 0 every ten seconds (fairplayd.A2) is not touched and has no record");
    for (unsigned i = 1; i <= 10; ++i) {
        at(400.0 + i);
        ended("SlowStarter", 1001, 134);
    }
    expect(!blocked("SlowStarter") && !has("SlowStarter"), "a life of more than a second is no end at once, by whatever it ended");
    ended("", 5, 6);
    ended(NULL, 5, 6);
    ended("NoHow", 5, 0);
    expect(records() == 0 && thor_storm_pausing == 0, "no name, no life, no way it ended: nothing is made of them (no record)");
    bool safe = true;
    for (unsigned i = 1; i <= 10; ++i) {
        at(500.0 + i);
        ended("kbd", 5, 6);
        ended("launchd", 5, 6);
        ended("SpringBoard", 5, 6);
        ended("backboardd", 5, 6);
        ended("lsd", 5, 6);
        ended("configd", 5, 6);
        ended("runningboardd", 5, 6);
        safe &= !blocked("kbd") && !blocked("launchd") && !blocked("SpringBoard") && !blocked("backboardd") && !blocked("lsd") &&
                !blocked("configd") && !blocked("runningboardd");
    }
    expect(safe && thor_storm_pausing == 0, "the processes without which there is no system (and, v274, kbd) are never paused by ten ends at once");
    for (unsigned i = 1; i <= 10; ++i) {
        at(600.0 + i);
        ended("Killed", 5, SIGKILL);
        ended("Terminated", 5, SIGTERM);
        ended("Exit137", 5, 137);
        ended("Exit143", 5, 143);
    }
    expect(records() == 0 && thor_storm_pausing == 0, "SIGKILL, SIGTERM and the exit statuses 137 and 143 are no ends at once (killed on purpose: jetsam, the watchdogs): no record is made");

    fprintf(stdout, "[3] the count and the gaps\n");
    reset();
    for (unsigned i = 0; i <= 6; ++i) {
        at(10.0 * i);
        ended("Gap", 20, 134);
    }
    at(122.0);
    ended("Gap", 20, 134);
    expect(!blocked("Gap") && gLineCount == 0, "a gap of more than a minute begins the count again: the eighth end after such a gap does not pause");
    for (unsigned i = 1; i <= 6; ++i) {
        at(122.0 + 10.0 * i);
        ended("Gap", 20, 134);
    }
    expect(!blocked("Gap") && gLineCount == 0, "seven of the new count: not yet");
    at(192.0);
    ended("Gap", 20, 134);
    expect(gLineCount == 1 && lineIs(0, "THOR STORM V274: Gap ended at once 8 times, each within a minute of the one before (the last one after "
                                        "20 ms of life, by 134): not started for 600 s (pause 1 of this boot)"), "and the eighth pauses, in one line");
    expect(blocked("Gap"), "and its start is refused");
    reset();
    for (unsigned i = 0; i <= 6; ++i) {
        at(10.0 * i);
        ended("Edge", 20, 134);
    }
    at(120.0);
    ended("Edge", 20, 134);
    expect(blocked("Edge"), "a gap of exactly a minute is no gap: the eighth end pauses");
    reset();
    for (unsigned i = 1; i <= 8; ++i) {
        at(70.0 * i);
        ended("Sparse", 20, 134);
    }
    expect(!blocked("Sparse"), "eight ends each more than a minute after the one before never pause (the count begins again at each)");
    reset();
    ended("Clean", 65, 0);
    expect(!has("Clean"), "a clean exit is named to neither rule: no record");
    reset();
    died("Once", SIGSEGV);
    ended("Once", 65, 134);
    ended("Once", 65, 128);
    ended("Once", 65, 255);
    expect(has("Once") && !blocked("Once"), "one death by signal and three ends at once pause by neither rule");
    reset();
    for (unsigned i = 0; i < 8; ++i) {
        at(1.0 * i);
        died("Mix", SIGSEGV);
    }
    expect(lineIs(0, "THOR STORM V251: Mix died 4 times by signal in 3000 ms: not started for 30 s (pause 1 of this boot)") &&
               lineIs(1, "THOR STORM V251: Mix died 4 times by signal in 3000 ms: not started for 60 s (pause 2 of this boot)") && gLineCount == 2,
           "eight deaths by signal within seven seconds pause twice by the rule of v251 (thirty seconds, then sixty)");
    expect(linesWith("THOR STORM V274: Mix") == 0, "and the rule of v274 says nothing of them here: a death is named to it only by kern_exit.c");
    expect(blocked("Mix") && lastLine("THOR STORM V251: Mix not started (pause 2: 1 refusals so far)"), "and its start is refused");
    reset();
    for (unsigned i = 0; i < 8; ++i) {
        at(1.0 * i);
        ended("Mix", 10, 134);
        died("Mix", SIGABRT);
    }
    expect(blocked("Mix"), "a process that dies by a crash signal in its first second is named to both rules (as kern_exit.c names it), and either pauses it");

    fprintf(stdout, "[4] the records: six places, and which gives way (v274, after a review)\n");
    reset();
    for (unsigned i = 0; i < 5; ++i) {
        at(1.0 * (i + 1));
        char name[32];
        snprintf(name, sizeof name, "CrashOld%u", i + 1);
        died(name, SIGSEGV);
    }
    at(50.0);
    died("CrashOld1", SIGSEGV);            // named again by a death: that counts for its place as well
    for (unsigned i = 1; i <= 7; ++i) {
        at(10.0 * i);
        ended("MessagesBlastDoo", 65, 134);
    }
    expect(has("CrashOld1") && has("CrashOld5") && has("MessagesBlastDoo"), "six names: five that died once long ago (one of them twice), and the helper that ended at once seven times");
    for (unsigned i = 0; i < 3; ++i) {
        at(80.0 + i);
        char name[32];
        snprintf(name, sizeof name, "OneOff%u", i + 1);
        ended(name, 30, 134);
    }
    expect(has("MessagesBlastDoo") && has("CrashOld1") && !has("CrashOld2") && !has("CrashOld3") && !has("CrashOld4") && has("CrashOld5"),
           "three more names take the places of the three records named longest ago (not CrashOld1, which a death named again at the 50th second), and not the helper's");
    at(90.0);
    ended("MessagesBlastDoo", 65, 134);
    expect(countLine("THOR STORM V274: MessagesBlastDoo ended at once 8 times, each within a minute of the one before (the last one after "
                    "65 ms of life, by 134): not started for 600 s (pause 1 of this boot)") == 1 && blocked("MessagesBlastDoo"),
           "so its eighth end still finds its count of seven: it is paused");
    at(100.0);
    ended("Newcomer", 30, 134);
    expect(has("CrashOld1") && !has("CrashOld5") && has("Newcomer"), "a record that pauses gives way only when every record pauses (the newcomer takes CrashOld5's place)");
    const unsigned locksPaused = storm_locks_taken;
    expect(blocked("MessagesBlastDoo") && storm_locks_taken == locksPaused + 1, "it is still refused (a start asks the lock while anything pauses)");
    expect(thor_storm_pausing == 1 && pausedRecords() == 1, "and counted once");
    reset();
    for (unsigned n = 0; n < 6; ++n) {
        for (unsigned i = 0; i < 8; ++i) {
            at(1.0 * (n * 8 + i));
            char name[8];
            snprintf(name, sizeof name, "P%u", n + 1);
            ended(name, 10, 134);
        }
    }
    expect(thor_storm_pausing == 6 && pausedRecords() == 6, "six names may pause at once (all the places)");
    at(50.0);
    ended("Seventh", 10, 134);
    expect(!has("P1") && has("P2") && has("P3") && has("P4") && has("P5") && has("P6") && has("Seventh") && thor_storm_pausing == 5 &&
               pausedRecords() == 5 && !blocked("P1") && blocked("P2"),
           "a seventh name takes the place of the record that pauses and was named longest ago, counted out (five pause)");

    fprintf(stdout, "[5] a pause that runs is not made shorter (v274, after a review)\n");
    reset();
    for (unsigned i = 1; i <= 8; ++i) {
        at(10.0 * i);
        ended("MessagesBlastDoo", 65, 134);
    }
    for (unsigned i = 0; i < 4; ++i) {
        at(90.0 + i);
        died("MessagesBlastDoo", SIGSEGV);
    }
    expect(lastLine("THOR STORM V251: MessagesBlastDoo died 4 times by signal in 3000 ms: not started for 587 s (pause 2 of this boot)"),
           "four deaths by signal during its pause of ten minutes: the line of v251 names the pause that stands, to the 680th second");
    at(153.1);
    expect(blocked("MessagesBlastDoo"), "not cut to the minute that rule computed: still refused after it");
    at(679.9);
    expect(blocked("MessagesBlastDoo"), "and a tenth of a second before the ten minutes");
    at(680.1);
    expect(!blocked("MessagesBlastDoo") && thor_storm_pausing == 0, "and started again when they are over");
    reset();
    for (unsigned i = 1; i <= 4; ++i) {
        at(1.0 * i);
        died("Both", SIGSEGV);
    }
    expect(lineIs(0, "THOR STORM V251: Both died 4 times by signal in 3000 ms: not started for 30 s (pause 1 of this boot)") && blocked("Both"),
           "four deaths by signal pause for thirty seconds (the rule of v251)");
    for (unsigned i = 1; i <= 8; ++i) {
        at(10.0 * i);
        ended("Both", 65, 134);
    }
    expect(lastLine("THOR STORM V274: Both ended at once 8 times, each within a minute of the one before (the last one after 65 ms of life, by 134): "
                    "not started for 600 s (pause 2 of this boot)"), "eight ends at once within its pause of thirty seconds make it ten minutes");
    at(100.0);
    expect(blocked("Both") && thor_storm_pausing == 1 && pausedRecords() == 1, "the longer pause stands, and is counted once");
    at(679.9);
    expect(blocked("Both"), "still refused at the 679.9th second");
    at(680.1);
    expect(!blocked("Both") && thor_storm_pausing == 0, "and started again at the 680th");

    fprintf(stdout, "[6] the rule of v251 as it was\n");
    reset();
    for (unsigned i = 1; i <= 4; ++i) {
        at(1.0 * i);
        died("Crash", SIGSEGV);
    }
    expect(lineIs(0, "THOR STORM V251: Crash died 4 times by signal in 3000 ms: not started for 30 s (pause 1 of this boot)") && blocked("Crash"), "thirty seconds first");
    at(33.9);
    expect(blocked("Crash"), "refused before they are over");
    at(34.1);
    expect(!blocked("Crash"), "and started again");
    for (unsigned i = 0; i < 4; ++i) {
        at(40.0 + i);
        died("Crash", SIGBUS);
    }
    expect(countLine("THOR STORM V251: Crash died 4 times by signal in 3000 ms: not started for 60 s (pause 2 of this boot)") == 1 && blocked("Crash"), "then sixty seconds");
    at(102.9);
    expect(blocked("Crash"), "still refused before the hundred and third second (the pause ran from the forty-third)");
    at(103.1);
    expect(!blocked("Crash"), "and started again then");
    for (unsigned i = 0; i < 4; ++i) {
        at(800.0 + i);
        died("Crash", SIGSEGV);
    }
    expect(lastLine("THOR STORM V251: Crash died 4 times by signal in 3000 ms: not started for 30 s (pause 1 of this boot)"), "and after ten quiet minutes the next loop is a new one (thirty seconds again)");
    reset();
    for (unsigned i = 0; i < 12; ++i) {
        at(1.0 * i);
        died("Killed", SIGKILL);
        died("Terminated", 15);
    }
    expect(!blocked("Killed") && !blocked("Terminated") && !has("Killed"), "SIGKILL and the other signals are not crashes: never paused by them (jetsam kills on purpose)");
    reset();
    for (unsigned i = 0; i < 12; ++i) {
        at(1.0 * i);
        died("kbd", SIGSEGV);
    }
    expect(!blocked("kbd"), "kbd is never paused by the rule of v251 either");
    reset();
    for (unsigned i = 0; i < 20; ++i) {
        at(3.0 * i);
        died("Spread", SIGSEGV);
    }
    expect(!blocked("Spread") && gLineCount == 0, "deaths three seconds apart are never four within five");
    reset();
    for (unsigned i = 0; i < 4; ++i) {
        at(10.0 + i);
        died("Long", SIGSEGV);
    }
    at(700.0);
    for (unsigned i = 0; i < 4; ++i) {
        at(700.0 + i);
        died("Long", SIGSEGV);
    }
    expect(lastLine("THOR STORM V251: Long died 4 times by signal in 3000 ms: not started for 30 s (pause 1 of this boot)"), "a first death long after the boot: no quiet ten minutes are read into a record that never died");
    reset();
    for (unsigned i = 1; i <= 8; ++i) {
        at(550.0 + 10.0 * i);
        ended("Steps", 65, 134);
    }
    for (unsigned i = 0; i < 4; ++i) {
        at(700.0 + i);
        died("Steps", SIGSEGV);
    }
    expect(lineIs(1, "THOR STORM V251: Steps died 4 times by signal in 3000 ms: not started for 527 s (pause 1 of this boot)"),
           "paused by the slow loop at the 630th second, then four deaths at the 700th: the longer pause stands (527 s of it), and the count of the rule of v251 begins again, for ten minutes passed without a death (pause 1)");
    at(1229.9);
    expect(blocked("Steps"), "still refused before the 1230th second, the end of the longer pause");
    at(1230.1);
    expect(!blocked("Steps"), "and started again then");
    for (unsigned i = 0; i < 4; ++i) {
        at(1300.0 + i);
        died("Steps", SIGSEGV);
    }
    expect(countLine("THOR STORM V251: Steps died 4 times by signal in 3000 ms: not started for 60 s (pause 2 of this boot)") == 1, "and the next one is the second (sixty seconds)");
    reset();
    for (unsigned i = 1; i <= 8; ++i) {
        at(1.0 * i);
        ended("CrashAtLaunch", 10, 134);    // kern_exit.c names a death by a crash signal to both rules, the slow loop first
        died("CrashAtLaunch", SIGABRT);
    }
    expect(blocked("CrashAtLaunch") && thor_storm_pausing == 1 && pausedRecords() == 1, "a process that crashes at its launch is paused by both rules and counted once");
    at(1400.0);
    for (unsigned i = 0; i < 4; ++i) {
        at(1400.0 + i);
        ended("CrashAtLaunch", 10, 134);
        died("CrashAtLaunch", SIGABRT);
    }
    expect(lineIs(0, "THOR STORM V251: CrashAtLaunch died 4 times by signal in 3000 ms: not started for 30 s (pause 1 of this boot)") &&
               lineIs(1, "THOR STORM V274: CrashAtLaunch ended at once 8 times, each within a minute of the one before (the last one after 10 ms of life, by 134): "
                          "not started for 600 s (pause 2 of this boot)") &&
               lineIs(2, "THOR STORM V251: CrashAtLaunch died 4 times by signal in 3000 ms: not started for 600 s (pause 3 of this boot)") && gLineCount == 5 &&
               lineIs(4, "THOR STORM V251: CrashAtLaunch died 4 times by signal in 3000 ms: not started for 30 s (pause 1 of this boot)"),
           "and after ten quiet minutes the next loop is a new one (thirty seconds again), though the slow loop named it last");

    fprintf(stdout, "[7] the name is cut as p_comm is\n");
    reset();
    for (unsigned i = 1; i <= 8; ++i) {
        at(1.0 * i);
        ended("MessagesBlastDoorService", 65, 134);
    }
    expect(has("MessagesBlastDoo") && blocked("MessagesBlastDoorService") && blocked("MessagesBlastDoor") && thor_storm_blocks("MessagesBlastDoorService", 25),
           "a name of twenty-five letters is one record of sixteen, and a start of any of them is refused");
    reset();
    for (unsigned i = 1; i <= 4; ++i) {
        at(1.0 * i);
        died("AegirPosterExtension", SIGSEGV);
    }
    expect(has("AegirPosterExten") && blocked("AegirPosterExten") && blocked("AegirPosterExtension") && !blocked("AegirPoster"),
           "a death too is recorded under the sixteen letters of its name, as p_comm has them, and a start of it is refused");
    fprintf(stdout, "[8] a pause whose time is over ends without a start of its name\n");
    reset();
    for (unsigned i = 1; i <= 8; ++i) {
        at(1.0 * i);
        ended("Left", 10, 134);
    }
    expect(thor_storm_pausing == 1 && pausedRecords() == 1 && blocked("Left"), "eight ends at once pause it");
    at(700.0);
    ended("Other", 10, 134);               // the pause ended at the 608th second; nobody starts "Left" again
    expect(thor_storm_pausing == 0 && pausedRecords() == 0 && has("Left"), "when either rule next takes the lock, a pause whose time is over is let go, and its record stays");
    const unsigned locks0 = storm_locks_taken;
    expect(!blocked("Left") && storm_locks_taken == locks0, "and a start asks no lock again (the lockless way was closed until then)");
    for (unsigned i = 1; i <= 7; ++i) {
        at(710.0 + i);
        ended("Left", 10, 134);
    }
    expect(!blocked("Left") && countLine("THOR STORM V274: Left ended at once 8 times, each within a minute of the one before (the last one after 10 ms of life, by 134): "
                                        "not started for 600 s (pause 1 of this boot)") == 1, "seven ends after it: not yet (the count began again at the pause)");
    at(718.0);
    ended("Left", 10, 134);
    expect(blocked("Left") && countLine("THOR STORM V274: Left ended at once 8 times, each within a minute of the one before (the last one after 10 ms of life, by 134): "
                                        "not started for 600 s (pause 2 of this boot)") == 1, "and the eighth pauses it again (pause 2)");
    expect(storm_locks_held == 0, "no mutex is left held");

    fprintf(stdout, failures ? "FAILURES %d\n" : "ALL PASS\n", failures);
    return failures ? 1 : 0;
}
