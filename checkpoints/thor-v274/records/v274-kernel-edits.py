#!/usr/bin/env python3
"""kernel274.py <xnu-work> apply|check: the kernel edits of v274 on the tree of thor-v273.

  (1) bsd/kern/thor_storm.h and bsd/kern/kern_exit.c: the slow loop.  MessagesBlastDoorService was started every ten
      seconds of the first session of v273 (191 times in 37 minutes) and ended within its first 65 milliseconds each time
      ("BlastDoor cannot run unsandboxed"), with no core-generating signal in the kernel's record, so the rule of v251
      (four deaths by a crash signal within five seconds) never saw it.  (With the panel off the system used 1.2 to 1.5
      seconds of processor time every ten seconds for half an hour, a seventh of a second in each second; the loop is a
      small part of that.)  A process that ends within its first second without success
      (a signal, or an exit of 128 or more: the crash reporter ends a process so), eight times with less than a minute
      between two, is not started for ten minutes.  In the wallpaper pane AegirPoster ends so too (an abort three quarters
      of a second after each start, forty-four times in forty seconds on v273) and is paused after its eighth start.
      fairplayd.A2, which leaves with an exit of 0 every ten seconds, is not touched, nor is a process killed by
      SIGKILL or SIGTERM within its first second (jetsam and the watchdogs kill on purpose).
      After an independent review: a record is let go by the instant either rule last named it (a process named only by
      this rule never died, and lost its count to the first other), one that pauses gives way only when all do, a pause
      that runs is never made shorter by the other rule, and kbd is never paused.  After a second reading: the ten quiet
      minutes of the rule of v251 are counted from the last death (not from this rule's naming), a pause whose time is
      over ends when either rule takes the lock, SIGKILL and SIGTERM are no ends at once, and the sandbox's sentinel is
      another word at every boot.
  (2) bsd/kern/kern_minimac.c: the sysctl security.mac.sandbox.sentinel, which the real Sandbox publishes and
      libsystem_sandbox reads (its absence is the best-grounded reason for that fatal error); and what one process asks
      of the Sandbox is said.
  (3) bsd/kern/kern_newsysctl.c: what the same process asks of sysctl and does not get is said.
  (4) osfmk/kern/thor_witness_v235.h: one line more.

  The C texts are written here with spaces (four a level) and put into the sources with tabs, as XNU's are."""
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()
mode = sys.argv[2]
ok = True


def T(text):
    """the indentation of every line: four spaces a level become tabs (a rest of spaces stays)"""
    out = []
    for line in text.split('\n'):
        bare = line.lstrip(' ')
        n = len(line) - len(bare)
        out.append('\t' * (n // 4) + ' ' * (n % 4) + bare)
    return '\n'.join(out)


def edit(relative, old, new):
    global ok
    old, new = T(old), T(new)
    path = root / relative
    text = path.read_text()
    if mode == 'apply':
        if text.count(new) == 1 and (old in new or old not in text):
            pass                                   # already made
        else:
            assert text.count(old) == 1 and text.count(new) == 0, (relative, text.count(old), text.count(new), old[:60])
            text = text.replace(old, new)
            path.write_text(text)
    text = path.read_text()
    good = text.count(new) == 1 and (old in new or old not in text)
    if not good:
        print('not in place:', relative, old[:60])
    return good


STORM = 'bsd/kern/thor_storm.h'
EXIT = 'bsd/kern/kern_exit.c'
MINIMAC = 'bsd/kern/kern_minimac.c'
NEWSYSCTL = 'bsd/kern/kern_newsysctl.c'
WITNESS = 'osfmk/kern/thor_witness_v235.h'

# (1) the slow loop
ok &= edit(STORM,
           '''extern bool thor_storm_blocks(const char *name, size_t length);
''',
           '''extern bool thor_storm_blocks(const char *name, size_t length);
/* v274: a process that is started again and again and ends at once, whatever ends it (a signal, or an exit of 128 or more:
 * the crash reporter ends a process so), is paused as well.  Called for every process that ends. */
extern void thor_storm_quick(const char *name, uint64_t life_ns, int how);
''')
ok &= edit(STORM,
           '''#define THOR_STORM_QUIET_NS      (600 * THOR_STORM_SECOND_NS)
''',
           '''#define THOR_STORM_QUIET_NS      (600 * THOR_STORM_SECOND_NS)
/* v274: the slow loop.  MessagesBlastDoorService was started every ten seconds of the first session of v273 (191 times in
 * 37 minutes) and ended within its first 65 milliseconds each time, with no core-generating signal in the kernel's
 * record: too seldom for the rule above, and not a death by a crash signal to it.  With the panel off the system used
 * 1.2 to 1.5 seconds of processor time every ten seconds for half an hour.  Eight such ends, each within a minute of the one
 * before, pause the process for ten minutes; while the pause runs its starts are refused as above. */
#define THOR_STORM_QUICK_NS       (1 * THOR_STORM_SECOND_NS)
#define THOR_STORM_QUICK_GAP_NS   (60 * THOR_STORM_SECOND_NS)
#define THOR_STORM_QUICK_ENDS     8
#define THOR_STORM_QUICK_PAUSE_S  600
''')
ok &= edit(STORM,
           '''    unsigned refused;                /* starts refused in the running pause */
    bool paused;
};
''',
           '''    unsigned refused;                /* starts refused in the running pause */
    bool paused;
    uint64_t quick_last;             /* v274: when it last ended at once */
    unsigned quick;                  /* v274: such ends since the last pause (or since a gap longer than a minute) */
    uint64_t seen;                   /* v274: when either rule last named it: the record named longest ago gives way */
};
''')
ok &= edit(STORM,
           '''static const char *const thor_storm_essential[] = {
    "launchd", "SpringBoard", "backboardd", "lsd", "configd", "runningboardd",
};
''',
           '''static const char *const thor_storm_essential[] = {
    "launchd", "SpringBoard", "backboardd", "lsd", "configd", "runningboardd",
    "kbd",                          /* v274: the keyboard's helper; for it a loop is the lesser evil too */
};
''')
ok &= edit(STORM,
           '''/* The record of this name; with create, an empty record (the one that died longest ago gives way). */
static struct thor_storm *
thor_storm_record(const char *name, size_t length, bool create)
{
    struct thor_storm *empty = NULL, *oldest = NULL;
    for (unsigned i = 0; i < THOR_STORM_SLOTS; ++i) {
        struct thor_storm *s = &thor_storms[i];
        if (!s->name[0]) {
            if (!empty) {
                empty = s;
            }
            continue;
        }
        if (strlen(s->name) == length && !memcmp(s->name, name, length)) {
            return s;
        }
        if (!oldest || s->last < oldest->last) {
            oldest = s;
        }
    }
    if (!create) {
        return NULL;
    }
    struct thor_storm *s = empty ? empty : oldest;
''',
           '''/* The record of this name; with create, an empty record, else one that was named longest ago gives way (v274: by the
 * instant of its last naming by either rule, not by its last death; a process named only by the slow loop never died),
 * and one that pauses only when they all do. */
static struct thor_storm *
thor_storm_record(const char *name, size_t length, bool create)
{
    struct thor_storm *empty = NULL, *oldest = NULL, *oldest_paused = NULL;
    for (unsigned i = 0; i < THOR_STORM_SLOTS; ++i) {
        struct thor_storm *s = &thor_storms[i];
        if (!s->name[0]) {
            if (!empty) {
                empty = s;
            }
            continue;
        }
        if (strlen(s->name) == length && !memcmp(s->name, name, length)) {
            return s;
        }
        if (s->paused) {
            if (!oldest_paused || s->seen < oldest_paused->seen) {
                oldest_paused = s;
            }
        } else if (!oldest || s->seen < oldest->seen) {
            oldest = s;
        }
    }
    if (!create) {
        return NULL;
    }
    struct thor_storm *s = empty ? empty : oldest ? oldest : oldest_paused;
''')
ok &= edit(STORM,
           '''    const size_t length = strlen(name);
    if (!length || thor_storm_is_essential(name, length)) {
        return;
    }
    static const unsigned seconds[] = {30, 60, 120, 240, 600};
''',
           '''    size_t length = strlen(name);
    if (!length || thor_storm_is_essential(name, length)) {
        return;
    }
    if (length >= THOR_STORM_NAME) {
        length = THOR_STORM_NAME - 1;         /* v274: a name longer than p_comm's is taken as the record keeps it */
    }
    static const unsigned seconds[] = {30, 60, 120, 240, 600};
''')
ok &= edit(STORM,
           '''            s->pauses = 0;                       /* ten quiet minutes: the next loop is a new one */
''',
           '''            s->pauses = 0;                       /* ten quiet minutes without a death: the next loop is a new one (counted
 * from the last death, not from the slow loop's last naming: a reading found that the other way never let a
 * process that crashes at its launch start over) */
''')
ok &= edit(STORM,
           '''        s->last = now;
        if (++s->deaths >= THOR_STORM_DEATHS && (within = now - s->first) <= THOR_STORM_WINDOW_NS) {
            const unsigned step = s->pauses < 4 ? s->pauses : 4;
            pause = s->pauses + 1;
            seconds_more = seconds[step];
            s->pauses = pause;
            s->until = now + (uint64_t)seconds_more * THOR_STORM_SECOND_NS;
''',
           '''        s->last = now;
        s->seen = now;                          /* v274 */
        if (++s->deaths >= THOR_STORM_DEATHS && (within = now - s->first) <= THOR_STORM_WINDOW_NS) {
            const unsigned step = s->pauses < 4 ? s->pauses : 4;
            pause = s->pauses + 1;
            seconds_more = seconds[step];
            s->pauses = pause;
            const uint64_t until = now + (uint64_t)seconds_more * THOR_STORM_SECOND_NS;
            if (!s->paused || until > s->until) {   /* v274: a pause that runs is not made shorter */
                s->until = until;
            }
            seconds_more = (unsigned)((s->until - now) / THOR_STORM_SECOND_NS);   /* v274: the pause that stands */
''')
ok &= edit(STORM,
           '''void
thor_storm_death(const char *name, int signal)
{
''',
           '''/* v274: a pause whose time is over ends here.  It ended in thor_storm_blocks only when its name was started again;
 * a name never started again kept its count, and so closed the lockless way, for the rest of the boot (a reading found
 * this).  Under the lock. */
static void
thor_storm_expire(uint64_t now)
{
    for (unsigned i = 0; i < THOR_STORM_SLOTS; ++i) {
        struct thor_storm *s = &thor_storms[i];
        if (s->paused && now >= s->until) {
            s->paused = false;
            __atomic_sub_fetch(&thor_storm_pausing, 1U, __ATOMIC_RELAXED);
        }
    }
}

void
thor_storm_death(const char *name, int signal)
{
''')
ok &= edit(STORM,
           '''    lck_mtx_lock(&thor_storm_lock);
    struct thor_storm *s = thor_storm_record(name, length, true);
    if (s) {
        if (now - s->last > THOR_STORM_QUIET_NS) {
''',
           '''    lck_mtx_lock(&thor_storm_lock);
    thor_storm_expire(now);
    struct thor_storm *s = thor_storm_record(name, length, true);
    if (s) {
        if (now - s->last > THOR_STORM_QUIET_NS) {
''')
ok &= edit(STORM,
           '''bool
thor_storm_blocks(const char *name, size_t length)
{
''',
           '''/* v274: every process that ends is named here with how long it lived and how it ended: 0 an exit of its own below 128,
 * a signal number otherwise.  A life of a second at most, ended without success, eight times with less than a minute
 * between two: the process is not started for ten minutes.  In the wallpaper pane AegirPoster ends so (an abort three
 * quarters of a second after each start, forty-four times in forty seconds on v273) and is paused after its eighth start. */
void
thor_storm_quick(const char *name, uint64_t life_ns, int how)
{
    if (!name || !*name || !how || life_ns > THOR_STORM_QUICK_NS) {
        return;
    }
    if (how == SIGKILL || how == SIGTERM || how == 128 + SIGKILL || how == 128 + SIGTERM) {
        return;                             /* killed on purpose (jetsam, the watchdogs): not a loop, as the rule above says */
    }
    size_t length = strlen(name);
    if (!length || thor_storm_is_essential(name, length)) {
        return;
    }
    if (length >= THOR_STORM_NAME) {
        length = THOR_STORM_NAME - 1;         /* v274: a name longer than p_comm's is taken as the record keeps it */
    }
    const uint64_t now = thor_storm_now();
    bool pausing = false;
    unsigned pause = 0;
    uint64_t pause_until = 0;
    lck_mtx_lock(&thor_storm_lock);
    thor_storm_expire(now);
    struct thor_storm *s = thor_storm_record(name, length, true);
    if (s) {
        if (!s->quick || now - s->quick_last > THOR_STORM_QUICK_GAP_NS) {
            s->quick = 0;
        }
        s->quick_last = now;
        s->seen = now;
        if (++s->quick >= THOR_STORM_QUICK_ENDS) {
            s->quick = 0;
            pause = ++s->pauses;
            const uint64_t until = now + (uint64_t)THOR_STORM_QUICK_PAUSE_S * THOR_STORM_SECOND_NS;
            if (!s->paused || until > s->until) {   /* a pause of the rule above that runs is not made shorter */
                s->until = until;
            }
            pause_until = s->until;
            if (!s->paused) {
                __atomic_add_fetch(&thor_storm_pausing, 1U, __ATOMIC_RELAXED);
            }
            s->paused = true;
            s->refused = 0;
            pausing = true;
        }
    }
    lck_mtx_unlock(&thor_storm_lock);
    if (pausing) {
        printf("THOR STORM V274: %s ended at once %u times, each within a minute of the one before (the last one after "
            "%llu ms of life, by %d): not started for %llu s (pause %u of this boot)\\n", name, (unsigned)THOR_STORM_QUICK_ENDS,
            (unsigned long long)(life_ns / 1000000ull), how, (unsigned long long)((pause_until - now) / THOR_STORM_SECOND_NS), pause);
    }
}

bool
thor_storm_blocks(const char *name, size_t length)
{
''')
ok &= edit(EXIT,
           '''#endif

    if (p->p_crash_behavior != 0 || p == initproc) {
        proc_handle_critical_exit(p, rv);
    }''',
           '''#endif

#if defined(ARM64_BOARD_CONFIG_PONG) && (DEVELOPMENT || DEBUG)
    /* v274: the slow loop (thor_storm.h): a process that is started again and again and ends within its first second
     * without success is not started for ten minutes.  How it ended: a signal, or an exit of 128 or more.  A start that
     * the rule refuses is no end at once: the refusal comes in exec_extract_strings, before the first set_proc_name, so
     * the child that is reaped for it has no name yet.  (A child that dies before its exec has none either.) */
    {
        uint64_t life_ns = 0;
        absolutetime_to_nanoseconds(mach_absolute_time() - p->p_stats->ps_start, &life_ns);
        thor_storm_quick(p->p_comm, life_ns, WTERMSIG(rv) ? WTERMSIG(rv) : (WEXITSTATUS(rv) >= 128 ? WEXITSTATUS(rv) : 0));
    }
#endif

    if (p->p_crash_behavior != 0 || p == initproc) {
        proc_handle_critical_exit(p, rv);
    }''')

# (2) the sandbox's sentinel sysctl, and what one process asks of the Sandbox
ok &= edit(MINIMAC,
           '''#include <sys/random.h>
''',
           '''#include <sys/random.h>
#include <sys/sysctl.h>        /* v274: SYSCTL_DECL and the sysctl of the sandbox's sentinel */
''')
ok &= edit(MINIMAC,
           '''/* Which request numbers have been seen: one log line each, to learn what user space asks for. */
static uint64_t minisandbox_seen;
''',
           '''/* v274: the sysctl the real Sandbox publishes and libsystem_sandbox reads (it asks the length of the value, then the
 * value, and names temporary files with it).  MessagesBlastDoorService reads it before it asks the Sandbox whether it
 * entered its state, and ends with "BlastDoor cannot run unsandboxed." when that read fails: so it died every ten
 * seconds from the first version that had the stand-in.  The word is a UUID in capitals (thirty-six letters), another
 * at every boot as the real one is read to be: user space may name temporary files with it, and what a boot left must
 * not be found by the next.  With its closing zero, as a process that asks for the whole length gets it whole. */
static char minisandbox_sentinel[40] = "sandbox";   /* another word at every boot (minimac_policy_init) */
SYSCTL_DECL(_security_mac);
SYSCTL_NODE(_security_mac, OID_AUTO, sandbox, CTLFLAG_RD | CTLFLAG_LOCKED, 0, "the sandbox (a stand-in: nothing is confined)");
SYSCTL_STRING(_security_mac_sandbox, OID_AUTO, sentinel, CTLFLAG_RD | CTLFLAG_LOCKED, minisandbox_sentinel, 0,
    "a word of the sandbox, that user space may know it is there");

/* Which request numbers have been seen: one log line each, to learn what user space asks for. */
static uint64_t minisandbox_seen;
/* v274: the requests of MessagesBlastDoorService that have been said (at most sixteen) */
static unsigned minisandbox_blast_shown;
''')
ok &= edit(MINIMAC,
           '''static int
minisandbox_policy_syscall(struct proc *p, int call, user_addr_t arg)
{
''',
           '''static int
minisandbox_policy_syscall(struct proc *p, int call, user_addr_t arg)
{
    /* v274: what the helper of Messages asks of the Sandbox is said (it asks for a state of its profile and takes
     * anything but success for "unsandboxed"); the answer of every call but 4, 5, 6 and 7 is 0. */
    if (!strncmp(p->p_comm, "MessagesBlastDoo", MAXCOMLEN)) {
        const unsigned shown = __atomic_fetch_add(&minisandbox_blast_shown, 1U, __ATOMIC_RELAXED);
        if (shown < 16) {
            uint32_t words[8] = {};
            (void)copyin(arg, words, sizeof words);
            printf("minisandbox: MessagesBlastDoorService asks request %d (the %u of this boot): %08x %08x %08x %08x %08x %08x %08x %08x\\n",
                call, shown + 1, words[0], words[1], words[2], words[3], words[4], words[5], words[6], words[7]);
        }
    }
''')

ok &= edit(MINIMAC,
           '''    mac_policy_register(&minisandbox_conf, &minisandbox_handle, NULL);
''',
           '''    {
        /* v274: the sandbox's sentinel is another word at every boot */
        unsigned char entropy[16];
        static const char hex[] = "0123456789ABCDEF";
        read_random(entropy, sizeof entropy);
        char *out = minisandbox_sentinel;
        for (unsigned i = 0; i < sizeof entropy; ++i) {
            if (i == 4 || i == 6 || i == 8 || i == 10) {
                *out++ = '-';
            }
            *out++ = hex[entropy[i] >> 4];
            *out++ = hex[entropy[i] & 15];
        }
        *out = 0;
    }
    mac_policy_register(&minisandbox_conf, &minisandbox_handle, NULL);
''')

# (3) what the same process asks of sysctl and does not get
ok &= edit(NEWSYSCTL,
           '''    error = userland_sysctl(FALSE, namestring, namestringlen, name, uap->namelen, &req, &oldlen);

    kfree_data(namestring, namestringlen);''',
           '''    error = userland_sysctl(FALSE, namestring, namestringlen, name, uap->namelen, &req, &oldlen);

#if defined(ARM64_BOARD_CONFIG_PONG) && (DEVELOPMENT || DEBUG)
    /* v274: what MessagesBlastDoorService asks of sysctl and does not get is said (at most eight times a boot): it
     * ends with "BlastDoor cannot run unsandboxed." when one such read fails. */
    if (error && !strncmp(p->p_comm, "MessagesBlastDoo", MAXCOMLEN)) {
        static unsigned pong_blast_sysctl;
        if (__atomic_fetch_add(&pong_blast_sysctl, 1U, __ATOMIC_RELAXED) < 8) {
            printf("PONG SYSCTL V274: MessagesBlastDoorService asked %u numbers (", uap->namelen);
            for (u_int i = 0; i < uap->namelen && i < 16; ++i) {
                printf("%s%d", i ? " " : "", name[i]);
            }
            printf(") and got error %d (the length stands at %lu bytes)\\n", error, (unsigned long)oldlen);
        }
    }
#endif

    kfree_data(namestring, namestringlen);''')

TAIL273 = ('carried: everything of v272 to v239, the v236 GPU hook, the v235 witness\\n");\n')
LINE274 = ('\tprintf("THOR WITNESS V274: a process that is started again and again and ends within its first second is not started '
           'for ten minutes (MessagesBlastDoorService was started every ten seconds of the first session of v273), the sandbox answers the sysctl that tells user space '
           'it is there (security.mac.sandbox.sentinel, which that helper reads before it asks for its state), the file service of the '
           'modem serves the files of /readwrite from memory (on v273 the modem wrote its server-check file seven times and was refused), '
           "the switcher of the globe's key is given two keyboards at least, and the page cache of the GPU counts its sizes and goes on "
           'reporting; carried: everything of v273 to v239, the v236 GPU hook, the v235 witness\\n");\n')


def witness():
    path = root / WITNESS
    text = path.read_text()
    if mode == 'apply':
        if text.count(LINE274) != 1:
            assert text.count(TAIL273) == 1, (text.count(TAIL273),)
            text = text.replace(TAIL273, TAIL273 + LINE274)
            path.write_text(text)
    text = path.read_text()
    return text.count(LINE274) == 1 and text.count(TAIL273) == 1 and text.index(TAIL273) < text.index(LINE274)


ok &= witness()
print('check:', 'ok' if ok else 'FAILED')
sys.exit(0 if ok else 1)
