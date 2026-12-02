#!/usr/bin/env python3
"""kernel274-review.py <kernel274.py>: what an independent reading of the storm rules, the sandbox's sentinel and the engine's
last revisions found (exact anchors; a second run refuses).
  1  the ten quiet minutes of the rule of v251 are counted from the last DEATH again (by `seen` they never passed for a
     process that crashes at launch: kern_exit.c names it to the slow loop first, and that stamps `seen`);
  2  SIGKILL and SIGTERM (and the exit statuses 137 and 143) are not ends at once: jetsam and the watchdogs kill on
     purpose, as the rule above says;
  4  a pause whose time is over ends when either rule next takes the lock (it ended only when its name was started again,
     and a name never started again kept the count above zero, and the lockless way closed, for the rest of the boot);
  3  a comment on why a refused start is not an end at once (it comes before the first set_proc_name, so the child has
     no name);
  4' the sentinel of the sandbox is another word at every boot (a UUID in capitals from read_random), not the constant
     "sandbox": user space may name temporary files with it;
  6  the line of the failing sysctl says the length as it stands."""
import sys
from pathlib import Path

p = Path(sys.argv[1])
s = p.read_text()
assert 'thor_storm_expire' not in s, 'in place'
TQ = "'" * 3


def q(text):
    """the text of a Python triple-quoted argument as the script holds it"""
    return TQ + text + TQ


def swap(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new)


def edit(old, new):
    swap(q(old), q(new))


# 1. the quiet minutes by the last death: the old argument of that edit and its new one
swap(q("        if (now - s->last > THOR_STORM_QUIET_NS) {\n"),
     q("            s->pauses = 0;                       /* ten quiet minutes: the next loop is a new one */\n"))
swap(q("        if (!s->seen || now - s->seen > THOR_STORM_QUIET_NS) {   /* v274: by either rule's last naming */\n"),
     q("""            s->pauses = 0;                       /* ten quiet minutes without a death: the next loop is a new one (counted
 * from the last death, not from the slow loop's last naming: a reading found that the other way never let a
 * process that crashes at its launch start over) */
"""))

# 4. a pause whose time is over ends under the lock: its definition before the rule of v251, its call in both rules
OLD_HEAD = "bool\nthor_storm_blocks(const char *name, size_t length)\n{\n"
DEATH_HEAD = "void\nthor_storm_death(const char *name, int signal)\n{\n"
EXPIRE = """/* v274: a pause whose time is over ends here.  It ended in thor_storm_blocks only when its name was started again;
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

"""
LOCK_OLD = """    lck_mtx_lock(&thor_storm_lock);
    struct thor_storm *s = thor_storm_record(name, length, true);
    if (s) {
"""
LOCK_NEW = """    lck_mtx_lock(&thor_storm_lock);
    thor_storm_expire(now);
    struct thor_storm *s = thor_storm_record(name, length, true);
    if (s) {
"""
QUICK_COMMENT = "/* v274: every process that ends is named here with how long it lived"
b = s.index(TQ + QUICK_COMMENT)
tail_of_head = ")\nok &= edit(STORM,\n           " + q(OLD_HEAD) + ",\n           "
head = s[:b]
assert head.endswith(tail_of_head), 'the edit of the slow loop is not laid out as expected'
s = (head[:-len(tail_of_head)] + ")\n" +
     "ok &= edit(STORM,\n           " + q(DEATH_HEAD) + ",\n           " + q(EXPIRE + DEATH_HEAD) + ")\n" +
     "ok &= edit(STORM,\n           " + q(LOCK_OLD) + ",\n           " + q(LOCK_NEW) + ")\n" +
     "ok &= edit(STORM,\n           " + q(OLD_HEAD) + ",\n           " + s[b:])
# 2. the kills on purpose are no ends at once; 4. the call in the slow loop
swap("""    if (!name || !*name || !how || life_ns > THOR_STORM_QUICK_NS) {
        return;
    }
    size_t length = strlen(name);""", """    if (!name || !*name || !how || life_ns > THOR_STORM_QUICK_NS) {
        return;
    }
    if (how == SIGKILL || how == SIGTERM || how == 128 + SIGKILL || how == 128 + SIGTERM) {
        return;                             /* killed on purpose (jetsam, the watchdogs): not a loop, as the rule above says */
    }
    size_t length = strlen(name);""")
swap("""    uint64_t pause_until = 0;
    lck_mtx_lock(&thor_storm_lock);
    struct thor_storm *s = thor_storm_record(name, length, true);""", """    uint64_t pause_until = 0;
    lck_mtx_lock(&thor_storm_lock);
    thor_storm_expire(now);
    struct thor_storm *s = thor_storm_record(name, length, true);""")
# 3. why a refused start is not an end at once
swap("""    /* v274: the slow loop (thor_storm.h): a process that is started again and again and ends within its first second
     * without success is not started for ten minutes.  How it ended: a signal, or an exit of 128 or more. */""", """    /* v274: the slow loop (thor_storm.h): a process that is started again and again and ends within its first second
     * without success is not started for ten minutes.  How it ended: a signal, or an exit of 128 or more.  A start that
     * the rule refuses is no end at once: the refusal comes in exec_extract_strings, before the first set_proc_name, so
     * the child that is reaped for it has no name yet.  (A child that dies before its exec has none either.) */""")
# 4'. the sentinel is another word at every boot
swap('static char minisandbox_sentinel[] = "sandbox";',
     'static char minisandbox_sentinel[40] = "sandbox";   /* another word at every boot (minimac_policy_init) */')
swap(""" * seconds from the first version that had the stand-in.  A word of eight bytes with its closing zero, as a process
 * that asks for eight of them gets them whole. */""", """ * seconds from the first version that had the stand-in.  The word is a UUID in capitals (thirty-six letters), another
 * at every boot as the real one is read to be: user space may name temporary files with it, and what a boot left must
 * not be found by the next.  With its closing zero, as a process that asks for the whole length gets it whole. */""")
REGISTER = "    mac_policy_register(&minisandbox_conf, &minisandbox_handle, NULL);\n"
INIT = """    {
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
""" + REGISTER
MARK = "# (3) what the same process asks of sysctl and does not get\n"
swap(MARK, "ok &= edit(MINIMAC,\n           " + q(REGISTER) + ",\n           " + q(INIT) + ")\n\n" + MARK)
# 6. the length as it stands
swap('            printf(") for at most %lu bytes and got error %d\\\\n", (unsigned long)oldlen, error);',
     '            printf(") and got error %d (the length stands at %lu bytes)\\\\n", error, (unsigned long)oldlen);')
# the docstring
swap("""      fairplayd.A2, which leaves with an exit of 0 every ten seconds, is not touched.
""", """      fairplayd.A2, which leaves with an exit of 0 every ten seconds, is not touched, nor is a process killed by
      SIGKILL or SIGTERM within its first second (jetsam and the watchdogs kill on purpose).
""")
swap("""      this rule never died, and lost its count to the first other), one that pauses gives way only when all do, a pause
      that runs is never made shorter by the other rule, and kbd is never paused.
""", """      this rule never died, and lost its count to the first other), one that pauses gives way only when all do, a pause
      that runs is never made shorter by the other rule, and kbd is never paused.  After a second reading: the ten quiet
      minutes of the rule of v251 are counted from the last death (not from this rule's naming), a pause whose time is
      over ends when either rule takes the lock, SIGKILL and SIGTERM are no ends at once, and the sandbox's sentinel is
      another word at every boot.
""")
p.write_text(s)
print("kernel274.py: the reading's findings are in")
