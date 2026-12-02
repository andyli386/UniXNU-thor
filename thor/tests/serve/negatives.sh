#!/bin/bash
# Negative tests of the modem server's host test for the engine of v274 (its second to fourth revisions): each run copies
# the sources into a scratch repository, undoes ONE change in the engine by an exact anchor (the run stops if the anchor is
# not found exactly once or the undo changes nothing), and expects run.sh's test to fail there (its own exit status 1, no
# sanitizer report) with the checks the change guards among the failures.
# usage: negatives.sh [<device repository>] [<ok lines of a passing run>]
set -uo pipefail
repo=${1:-$(cd "$(dirname "$0")/../../.." && pwd)}
all=${2:-231}
root=$(mktemp -d) || exit 2
export NEG_ROOT=$root
wrong=0

copy() {   # copy <name>: a scratch repository with the engine as it is
    local name=$1
    mkdir -p "$root/$name/drivers/PongPower" || return 2
    cp "$repo"/drivers/PongPower/{ThorMssServe.inc,QcomGlink.h,QcomScm.h,QcomSmem.h,ThorPdLocator.h,ThorQrtrProbe.h,ThorSsctlFields.h,ThorUimStatus.h} "$root/$name/drivers/PongPower/"
}

undo() {   # undo <name> <python body>: the body rewrites $root/<name>/drivers/PongPower/ThorMssServe.inc through s
    local name=$1 body=$2
    copy "$name" || return 2
    NEG_INC="$root/$name/drivers/PongPower/ThorMssServe.inc" python3 -I -c '
import os, sys
from pathlib import Path
p = Path(os.environ["NEG_INC"])
s = p.read_text()
exec(sys.stdin.read())
assert s != p.read_text(), "the undo changed nothing"
p.write_text(s)
' <<< "$body" || { echo "UNDO FAILED: $name"; wrong=$((wrong + 1)); return 2; }
}

run() {   # run <name> <the words that name the checks the undone change made pass>
    local name=$1; shift
    local out="$root/$name.out"
    /bin/bash "$repo/thor/tests/serve/run.sh" "$root/$name" > "$out" 2>&1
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

# the unchanged sources pass
copy asis
/bin/bash "$repo/thor/tests/serve/run.sh" "$root/asis" > "$root/asis.out" 2>&1
if [ $? -eq 0 ] && [ "$(grep -c '  ok' "$root/asis.out")" = "$all" ] && [ "$(grep -c 'ALL PASS' "$root/asis.out")" = 1 ]; then echo "PASS  asis: ALL PASS, $all lines"
else echo "WRONG asis"; wrong=$((wrong + 1)); fi

# C2  a new request from the port of a finished transfer released it at once (the first revision): the letting go comes BEFORE the answer
undo c2 '
old = """            if (t.done) {
                t.retiring = true;
                break;
            }"""
assert s.count(old) == 1
s = s.replace(old, """            if (t.done) {
                tftpRelease(t);
                break;
            }""")
'
run c2 "its answer goes first, from another port"

# C3  the first block of a read without options waits for the poll
undo c3-first '
old = """    } else {
        t.sequence = 1;
        tftpData(t);
    }
    tftpFlush(t, unsigned(slot));"""
assert s.count(old) == 1
s = s.replace(old, """    } else {
        t.sequence = 1;
        tftpData(t);
    }""")
'
run c3-first "its only block goes with the request"

# C3  a request with options is answered at the poll (writes with options, reads with options)
undo c3-options '
old = """        tftpQueue(t, bytes);
    } else if (t.write) {"""
assert s.count(old) == 1
s = s.replace(old, """        tftpQueue(t, bytes);
        return;
    } else if (t.write) {""")
'
run c3-options "they go with the request" "a read with options begins"

# C3  a write without options is answered at the poll
undo c3-write-first '
old = """        tftpPut16(t.packet + 2, 0);
        tftpQueue(t, 4);
    } else {"""
assert s.count(old) == 1
s = s.replace(old, """        tftpPut16(t.packet + 2, 0);
        tftpQueue(t, 4);
        return;
    } else {""")
'
run c3-write-first "its first acknowledgement goes with the request"

# C3  the next block of a read waits for the poll
undo c3-read '
old = """            if (t.terminal) { ++gTftpReadDone; t.retiring = true; }
            else { ++t.sequence; tftpData(t); }
            tftpFlush(t, index);"""
assert s.count(old) == 1
s = s.replace(old, """            if (t.terminal) { ++gTftpReadDone; t.retiring = true; }
            else { ++t.sequence; tftpData(t); }""")
'
run c3-read "each next block with its acknowledgement" "brings block 5, at its arrival"

# C3  the first block after the options waits for the poll
undo c3-read-first '
old = """            t.oack = false;
            t.life = life;
            tftpData(t);
            tftpFlush(t, index);
            return;"""
assert s.count(old) == 1
s = s.replace(old, """            t.oack = false;
            t.life = life;
            tftpData(t);
            return;""")
'
run c3-read-first "the first block with the acknowledgement of block 0"

# rev4  a last acknowledgement that comes again is answered at the timeout only
undo c3-read-again '
old = """        if (block + 1 == t.sequence) { const uint64_t held = t.life; t.pending = true; tftpFlush(t, index); t.life = held; return; }
"""
assert s.count(old) == 1
s = s.replace(old, "")
'
run c3-read-again "brings the last block again, at once, and nothing is counted twice"

# the repeated acknowledgement of a read counts the block's bytes again
undo read-twice '
old = """        if (block + 1 == t.sequence) { const uint64_t held = t.life; t.pending = true; tftpFlush(t, index); t.life = held; return; }"""
assert s.count(old) == 1
s = s.replace(old, """        if (block + 1 == t.sequence) { gTftpReadBytes += t.dataBytes; const uint64_t held = t.life; t.pending = true; tftpFlush(t, index); t.life = held; return; }""")
'
run read-twice "nothing is counted twice"

# C3  the acknowledgement of a write waits for the poll
undo c3-write '
old = """        if (length < t.block) { t.done = true; ++gTftpWriteDone; }
        /* said at once: the client'"'"'s next block is taken before it is looked for again */
        tftpFlush(t, index);"""
assert s.count(old) == 1
s = s.replace(old, """        if (length < t.block) { t.done = true; ++gTftpWriteDone; }""")
'
run c3-write "each of its blocks is acknowledged at its arrival" "acknowledged at its arrival, and its port waits"

# C3  a block of a write that comes again is answered at the poll
undo c3-write-again '
old = """            t.pending = true;
            tftpFlush(t, index);
            t.life = before;"""
assert s.count(old) == 1, s.count(old)
s = s.replace(old, """            t.pending = true;
            t.life = before;""")
'
run c3-write-again "acknowledged again, at its arrival, and counted once" "answered again at its arrival, and counted once"

# C3  the same request again is answered at the poll
undo c3-request-again '
old = """            if (t.packetBytes) { t.pending = true; tftpFlush(t, unsigned(&t - gTftp)); }"""
assert s.count(old) == 1
s = s.replace(old, """            if (t.packetBytes) t.pending = true;""")
'
run c3-request-again "that answer goes again at its arrival, from the same port"

# C3  a refusal waits for the poll
undo c3-refuse '
old = """    tftpQueue(t, 4 + sizeof text);
    tftpFlush(t, unsigned(&t - gTftp));"""
assert s.count(old) == 1
s = s.replace(old, """    tftpQueue(t, 4 + sizeof text);""")
'
run c3-refuse "a file the store has not got" "a write under the firmware" "the ninth file is refused" "past the file: refused (error 3)" "refused with error 4 at its arrival"

# C4  the end of a finished transfer's grace is an error again
undo c4 '
old = "if (now >= t.life) { if (!t.done) { ++gTftpErrors; gTftpLastError = 9; } tftpRelease(t); continue; }"
assert s.count(old) == 1
s = s.replace(old, "if (now >= t.life) { ++gTftpErrors; gTftpLastError = 9; tftpRelease(t); continue; }")
'
run c4 "without an error"

# the second writer of one file is refused again (error 6)
undo busy '
old = """    if (kind < 0) { tftpRefuse(t, 2, "a name outside the store"); return; }"""
assert s.count(old) == 1
s = s.replace(old, old + """
    if (t.write) {
        for (const auto &other : gTftp) {
            if (other.used && !other.retiring && !other.done && other.file >= 0 && !strcmp(gTftpFiles[other.file].name, name)) { tftpRefuse(t, 6, "another transfer holds the file"); return; }
        }
    }""")
'
run busy "not refused"

# C1  blocks of 1024 again
undo c1 '
old = "constexpr unsigned kTftpSessions = 4, kTftpBlock = 512,"
assert s.count(old) == 1
s = s.replace(old, "constexpr unsigned kTftpSessions = 4, kTftpBlock = 1024,")
'
run c1 "block 512: the block is not above 512" "hundred and twenty-ninth block of 512 bytes is past the file"

# a write under the firmware's directories is "not found" again (error 1)
undo fw '
old = """        tftpRefuse(t, 2, "a write under the directories of the firmware, which are not written");"""
assert s.count(old) == 1
s = s.replace(old, """        tftpRefuse(t, 1, "a write under the directories of the firmware, which are not written");""")
'
run fw "a write under the firmware"

# v279  the firmware volume: its path mapping, and the load of the file
undo volume-path '
old = """    t.firmware = kind == 2;"""
assert s.count(old) == 1
s = s.replace(old, """    t.firmware = false;""")
'
run volume-path "a file of the firmware volume is answered" "not in the volume is refused"

undo volume-load '
old = """    const int error = thor_modem_file_load(name, data, kTftpFirmwareMost, &bytes);"""
assert s.count(old) == 1, s.count(old)
s = s.replace(old, """    const int error = -1; (void)thor_modem_file_load;""")
'
run volume-load "a file of the firmware volume is answered" "its first block comes from the storage driver"

# the data of a read is taken from the first byte, not from the fifth (the seek is not kept)
undo seek '
old = """    t.offset = seek;
    t.remaining -= seek;"""
assert s.count(old) == 1
s = s.replace(old, """    t.remaining -= seek;""")
'
run seek "the data begins at the fifth byte"

# a write does not begin its file again: the old bytes stay under the new ones
undo truncate '
old = """    memcpy(f.name, t.name, sizeof f.name);
    f.bytes = 0;"""
assert s.count(old) == 1
s = s.replace(old, """    memcpy(f.name, t.name, sizeof f.name);""")
'
run truncate "two begun writes left is empty"

# the store's limit: a size declared above a file of the store is taken (no refusal before anything is made)
undo big '
old = """    if (t.write && declared && declared > kTftpFileMost) return kErrTooBig;   /* before anything is made for it */
"""
assert s.count(old) == 1
s = s.replace(old, "")
'
run big "a size declared beyond a file of the store"

# a place beyond the file is read (the seek is not refused)
undo beyond '
old = """    if (!t.write && seek > t.remaining) { tftpRefuse(t, 2, "a place beyond the file"); return; }"""
assert s.count(old) == 1
s = s.replace(old, """    if (!t.write && seek > t.remaining) seek = t.remaining;""")
'
run beyond "a place beyond the file"

# a read that asks for a size is given the whole file
undo rsize '
old = """    if (!t.write && readSize && t.remaining > readSize) t.remaining = readSize;
"""
assert s.count(old) == 1
s = s.replace(old, "")
'
run rsize "brings the last block at once (488 bytes)" "1000 bytes read: 3504"

# the window: an option that is not a number is taken
undo number '
old = """        if (!tftpNumber(value, number)) { tftpRefuse(t, 8, "an option without a number"); return; }"""
assert s.count(old) == 1
s = s.replace(old, """        if (!tftpNumber(value, number)) continue;""")
'
run number "a block size that is not a number"

# a name that climbs out of the store is taken
undo climb '
old = """    if (kind < 0) { tftpRefuse(t, 2, "a name outside the store"); return; }"""
assert s.count(old) == 1
s = s.replace(old, """    if (kind < 0 && strcmp(asked, "/readwrite/../x")) { tftpRefuse(t, 2, "a name outside the store"); return; }
    if (kind < 0) (void)snprintf(name, sizeof name, "x");""")
'
run climb "a name that climbs out of the store"

# a mode that is not octet is taken
undo mode '
old = """    if (strcmp(mode, "octet")) { tftpRefuse(t, 4, "a mode that is not octet"); return; }"""
assert s.count(old) == 1
s = s.replace(old, "")
'
run mode "a mode that is not octet"


# rev5  any packet gave a transfer thirty seconds more again (a client could hold a place all day)
undo keep-anything '
old = """    const uint64_t life = tftpNow() + (t.timeout + 5000 > kTftpLifeMs ? t.timeout + 5000 : kTftpLifeMs);
    const uint64_t before = t.life;
"""
assert s.count(old) == 1
s = s.replace(old, """    t.life = tftpNow() + (t.timeout + 5000 > kTftpLifeMs ? t.timeout + 5000 : kTftpLifeMs);
    const uint64_t life = t.life;
    const uint64_t before = t.life;
""")
'
run keep-anything "at the end of its four seconds its port is let go" "thirty seconds after the block that moved it the read is let go" "at the fiftieth second"

# rev5  a repeated acknowledgement of a read lengthens the read by what its resend sets
undo dup-keeps '
old = "        if (block + 1 == t.sequence) { const uint64_t held = t.life; t.pending = true; tftpFlush(t, index); t.life = held; return; }"
assert s.count(old) == 1
s = s.replace(old, "        if (block + 1 == t.sequence) { t.pending = true; tftpFlush(t, index); return; }")
'
run dup-keeps "thirty seconds after the block that moved it the read is let go"

# rev5  a live write is kept by every repeat of its block
undo repeats-unbounded '
old = "            if (!finished && ++t.repeats < kTftpTries) t.life = life;"
assert s.count(old) == 1
s = s.replace(old, "            if (!finished) { ++t.repeats; t.life = life; }")
'
run repeats-unbounded "at the fiftieth second"

# rev5  the resend on a repeated block lengthens the transfer by what the resend sets
undo repeat-raise '
old = "            t.life = before;                                            /* what was said goes again, and the time is as it was */\n"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "")
'
run repeat-raise "at the end of its four seconds its port is let go" "at the fiftieth second"

echo "scratch: $root; wrong: $wrong"
exit $wrong
