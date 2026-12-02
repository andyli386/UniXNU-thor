#!/bin/bash
# Negative tests of the storm rules' host test: each run copies the header of the kernel's working copy into a scratch
# one, undoes ONE change of v274 by an exact anchor (the run stops if the anchor is not found exactly once or the undo
# changes nothing), and expects run.sh's test to fail there (its own exit status 1, no sanitizer report) with the checks the
# change guards among the failures.
# usage: negatives.sh [<kernel's working copy>] [<ok lines of a passing run>]
set -uo pipefail
repo=$(cd "$(dirname "$0")/../../.." && pwd)
work=${1:-$(cd "$repo/../../.." && pwd)/work/v274-unified}
all=${2:-62}
header=$work/build-tree/.cache/xnu-work/bsd/kern/thor_storm.h
root=$(mktemp -d) || exit 2
export NEG_ROOT=$root
wrong=0

undo() {   # undo <name> <python body>: the body rewrites $root/<name>/build-tree/.cache/xnu-work/bsd/kern/thor_storm.h through s
    local name=$1 body=$2
    mkdir -p "$root/$name/build-tree/.cache/xnu-work/bsd/kern" || return 2
    cp "$header" "$root/$name/build-tree/.cache/xnu-work/bsd/kern/thor_storm.h" || return 2
    NEG_HEADER="$root/$name/build-tree/.cache/xnu-work/bsd/kern/thor_storm.h" python3 -I -c '
import os, sys
from pathlib import Path
p = Path(os.environ["NEG_HEADER"])
s = p.read_text()
exec(sys.stdin.read())
assert s != p.read_text(), "the undo changed nothing"
p.write_text(s)
' <<< "$body" || { echo "UNDO FAILED: $name"; wrong=$((wrong + 1)); return 2; }
}

run() {   # run <name> <the words that name the checks the undone change made pass>
    local name=$1; shift
    local out="$root/$name.out"
    /bin/bash "$repo/thor/tests/storm/run.sh" "$root/$name" > "$out" 2>&1
    local rc=$?
    local ok fails named
    ok=$(grep -c '  ok' "$out"); fails=$(grep -c '^  FAIL' "$out")
    named=0
    for w in "$@"; do grep -q -- "^  FAIL .*$w" "$out" && named=$((named + 1)); done
    if [ $rc -eq 1 ] && [ "$ok" -lt "$all" ] && [ "$named" = "$#" ] && ! grep -q 'ALL PASS\|AddressSanitizer\|runtime error' "$out"; then
        echo "PASS  $name: $ok ok of $all, $fails FAIL (as it should be), the $named named among them"
    else
        echo "WRONG $name: rc=$rc, $ok ok, $fails FAIL, $named of $# named found"
        grep '^  FAIL' "$out" | cut -c1-200 | sed 's/^/        /'
        wrong=$((wrong + 1))
    fi
}

# the unchanged header passes
mkdir -p "$root/asis/build-tree/.cache/xnu-work/bsd/kern" && cp "$header" "$root/asis/build-tree/.cache/xnu-work/bsd/kern/"
/bin/bash "$repo/thor/tests/storm/run.sh" "$root/asis" > "$root/asis.out" 2>&1
if [ $? -eq 0 ] && [ "$(grep -c '  ok' "$root/asis.out")" = "$all" ] && [ "$(grep -c 'ALL PASS' "$root/asis.out")" = 1 ]; then echo "PASS  asis: ALL PASS, $all lines"
else echo "WRONG asis"; wrong=$((wrong + 1)); fi

# the count: seven ends, or lives of two seconds, or a clean exit, or a gap of a minute
undo seven '
old = "#define THOR_STORM_QUICK_ENDS     8"
assert s.count(old) == 1
s = s.replace(old, "#define THOR_STORM_QUICK_ENDS     7")
'
run seven "seven ends are not enough"
undo twoseconds '
old = "#define THOR_STORM_QUICK_NS       (1 * THOR_STORM_SECOND_NS)"
assert s.count(old) == 1
s = s.replace(old, "#define THOR_STORM_QUICK_NS       (2 * THOR_STORM_SECOND_NS)")
'
run twoseconds "a life of more than a second"
undo clean '
old = "if (!name || !*name || !how || life_ns > THOR_STORM_QUICK_NS) {"
assert s.count(old) == 1
s = s.replace(old, "if (!name || !*name || life_ns > THOR_STORM_QUICK_NS) {")
'
run clean "fairplayd.A2) is not touched" "no way it ended"
undo gap '
old = "if (!s->quick || now - s->quick_last > THOR_STORM_QUICK_GAP_NS) {"
assert s.count(old) == 1
s = s.replace(old, "if (!s->quick || now - s->quick_last >= THOR_STORM_QUICK_GAP_NS) {")
'
run gap "a gap of exactly a minute is no gap"
undo nogap '
old = "if (!s->quick || now - s->quick_last > THOR_STORM_QUICK_GAP_NS) {"
assert s.count(old) == 1
s = s.replace(old, "if (!s->quick) {")
'
run nogap "begins the count again" "each more than a minute after the one before"
undo tenminutes '
old = "#define THOR_STORM_QUICK_PAUSE_S  600"
assert s.count(old) == 1
s = s.replace(old, "#define THOR_STORM_QUICK_PAUSE_S  300")
'
run tenminutes "ten minutes are over" "pause it again"

# kbd essential (to both rules)
undo kbd '
old = "\t\"kbd\",                          /* v274: the keyboard'"'"'s helper; for it a loop is the lesser evil too */\n"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "")
'
run kbd "(and, v274, kbd)" "kbd is never paused by the rule of v251"

# the records
undo by-last '
old = "\t\t} else if (!oldest || s->seen < oldest->seen) {"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "\t\t} else if (!oldest || s->last < oldest->last) {")
'
run by-last "take the places of the three records named longest ago" "still finds its count of seven" "gives way only when every record pauses"
undo seen-death '
old = "\t\ts->last = now;\n\t\ts->seen = now;                          /* v274 */\n"
assert s.count(old) == 1
s = s.replace(old, "\t\ts->last = now;\n")
'
run seen-death "three more names take the places" "gives way only when every record pauses"
undo paused-first '
old = "struct thor_storm *s = empty ? empty : oldest ? oldest : oldest_paused;"
assert s.count(old) == 1
s = s.replace(old, "struct thor_storm *s = empty ? empty : oldest_paused ? oldest_paused : oldest;")
'
run paused-first "gives way only when every record pauses" "still refused (a start asks the lock while anything pauses)"
undo all-paused '
old = "struct thor_storm *s = empty ? empty : oldest ? oldest : oldest_paused;"
assert s.count(old) == 1
s = s.replace(old, "struct thor_storm *s = empty ? empty : oldest;")
'
run all-paused "counted out (five pause)"

# a pause that runs
undo shortened-death '
old = "\t\t\tif (!s->paused || until > s->until) {   /* v274: a pause that runs is not made shorter */\n\t\t\t\ts->until = until;\n\t\t\t}\n\t\t\tseconds_more"
assert s.count(old) == 1
s = s.replace(old, "\t\t\ts->until = until;\n\t\t\tseconds_more")
'
run shortened-death "not cut to the minute that rule computed"
# (the slow loop's own pause is ten minutes from now, never shorter than one that runs: there is nothing to undo there)
undo stands '
old = "\t\t\tseconds_more = (unsigned)((s->until - now) / THOR_STORM_SECOND_NS);   /* v274: the pause that stands */\n"
assert s.count(old) == 1
s = s.replace(old, "")
'
run stands "names the pause that stands"
undo quiet-by-seen '
old = "if (now - s->last > THOR_STORM_QUIET_NS) {"
assert s.count(old) == 1
s = s.replace(old, "if (!s->seen || now - s->seen > THOR_STORM_QUIET_NS) {")
'
run quiet-by-seen "after ten quiet minutes the next loop is a new one (thirty seconds again), though the slow loop" "the count of the rule of v251 begins again"

# a kill on purpose is an end at once again
undo kills-count '
old = "\tif (how == SIGKILL || how == SIGTERM || how == 128 + SIGKILL || how == 128 + SIGTERM) {\n\t\treturn;                             /* killed on purpose (jetsam, the watchdogs): not a loop, as the rule above says */\n\t}\n"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "")
'
run kills-count "SIGKILL, SIGTERM and the exit statuses 137 and 143 are no ends at once"

# a pause whose time is over is not let go until its name is started again
undo no-expire '
old = "\tthor_storm_expire(now);\n"
assert s.count(old) == 2, s.count(old)
s = s.replace(old, "")
'
run no-expire "a pause whose time is over is let go" "a start asks no lock again"
undo counted '
old = "\t\t\tpause_until = s->until;\n\t\t\tif (!s->paused) {\n\t\t\t\t__atomic_add_fetch(&thor_storm_pausing, 1U, __ATOMIC_RELAXED);\n\t\t\t}"
assert s.count(old) == 1
s = s.replace(old, "\t\t\tpause_until = s->until;")
'
run counted "the eighth end, within a minute of the seventh, pauses it"

# the name
undo cut-quick '
old = "\tif (length >= THOR_STORM_NAME) {\n\t\tlength = THOR_STORM_NAME - 1;         /* v274: a name longer than p_comm'"'"'s is taken as the record keeps it */\n\t}\n\tconst uint64_t now"
assert s.count(old) == 1
s = s.replace(old, "\tconst uint64_t now")
'
run cut-quick "a name of twenty-five letters is one record of sixteen"
undo cut-death '
old = "\tif (length >= THOR_STORM_NAME) {\n\t\tlength = THOR_STORM_NAME - 1;         /* v274: a name longer than p_comm'"'"'s is taken as the record keeps it */\n\t}\n\tstatic const unsigned seconds[]"
assert s.count(old) == 1
s = s.replace(old, "\tstatic const unsigned seconds[]")
'
run cut-death "a death too is recorded under the sixteen letters"

# the rule of v251: its window, its signals, its first step
undo window '
old = "#define THOR_STORM_WINDOW_NS     (5 * THOR_STORM_SECOND_NS)"
assert s.count(old) == 1
s = s.replace(old, "#define THOR_STORM_WINDOW_NS     (10 * THOR_STORM_SECOND_NS)")
'
run window "never four within five"
undo signals '
old = "\tcase SIGSEGV:\n"
assert s.count(old) == 1
s = s.replace(old, "\tcase SIGKILL:\n\tcase SIGSEGV:\n")
'
run signals "SIGKILL and the other signals are not crashes"
undo first '
old = "static const unsigned seconds[] = {30, 60, 120, 240, 600};"
assert s.count(old) == 1
s = s.replace(old, "static const unsigned seconds[] = {30, 30, 120, 240, 600};")
'
run first "then sixty seconds" "pause twice by the rule of v251 (thirty seconds, then sixty)"

echo "scratch: $root; wrong: $wrong"
exit $wrong
