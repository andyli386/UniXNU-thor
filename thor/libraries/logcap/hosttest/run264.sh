#!/bin/bash
# Host test of the log capture library v264.  Prints, for the names SpringBoard, backboardd, Freeform, kbd,
# PosterBoard, MessagesBlastDoorService, runningboardd (v271) and Other, the lines the library passed on (here into a file, on the phone
# into the kernel's diagnostic channel) and the exit status of each run; then it names what the desktop's run must
# show (v264: stability mode).  run.sh (v244) and run247.sh stay for the libraries of those versions.
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
# Every run under a watchdog (30 s): a crashed run must not hang the test.
limited() { local secs=$1; shift; "$@" & local p=$!; ( sleep "$secs"; kill $p 2>/dev/null ) & local w=$!; wait $p; local r=$?; kill $w 2>/dev/null; wait $w 2>/dev/null; return $r; }
trap 'rm -rf "$work"' EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror "$here/../logcap264.c" -o "$work/libpong-logcap.dylib" || exit 2
failed=0
for name in SpringBoard backboardd Freeform kbd PosterBoard MessagesBlastDoorService runningboardd Other; do
  xcrun clang -Os -Wall -Wextra -Werror "$here/main264.c" -o "$work/$name" || exit 2
  out=$work/$name.txt
  status=0
  PONG_LOGCAP_TEST_FILE="$out" DYLD_INSERT_LIBRARIES="$work/libpong-logcap.dylib" limited 30 "$work/$name" 2>"$work/$name.stderr" || status=$?
  echo "== $name: exit status ${status:-0}; left on stderr: $(wc -c < "$work/$name.stderr" | tr -d ' ') bytes; $(grep -c '' "$out" 2>/dev/null || echo 0) lines passed on"
  sed 's/^/   /' "$out" 2>/dev/null || echo "   (nothing captured)"
  status=0
  if [ "$name" = SpringBoard ]; then
    check() { if [ "$2" = 0 ]; then echo "  ok   $1"; else echo "  FAIL $1"; failed=1; fi; }
    grep -q 'SBRestartManager: the desktop is to be restarted (a test)' "$out"; check "SpringBoard (stability mode of v264) passes a line with a word of stability on at once" $?
    # v273: the first line the kernel's log gets from a captured process (here on this Mac os_log is never mirrored)
    head -n 1 "$out" | grep -q '^Pong Probe: log v264: capturing the error output of SpringBoard (mode [0-9]*, up to [0-9]* and [0-9]* lines, [0-9]* s, os_log not mirrored)$'; check "SpringBoard's first line says what is captured (v273: the line goes to the test's file as to the kernel's channel)" $?
    grep -q 'WallpaperKit: Looking for default wallpaper' "$out"; check "SpringBoard passes its wallpaper line, as in v247" $?
    grep -q 'an error line of the noisy kind' "$out"; [ $? = 0 ] && bad=1 || bad=0; check "SpringBoard does not pass a line with 'error' alone (crash mode's indicators are not its)" $bad
    grep -q 'noise: a line about nothing at all' "$out"; [ $? = 0 ] && bad=1 || bad=0; check "SpringBoard does not pass a line of nothing, as in v247" $bad
  fi
  status=0
  if [ "$name" = runningboardd ]; then
    # v271: lifecycle mode: only the lines with a word of the life of a process are passed on
    check() { if [ "$2" = 0 ]; then echo "  ok   $1"; else echo "  FAIL $1"; failed=1; fi; }
    grep -q 'RBProcess: app<com.apple.Preferences>:324 Suspending task.' "$out"; check "runningboardd (lifecycle mode of v271) passes a line with 'suspend'" $?
    grep -q 'RBProcess: app<com.apple.Preferences>:324 Resuming task.' "$out"; check "runningboardd passes a line with 'resum'" $?
    grep -q 'pid_resume() returned unexpected error 5: Input/output error' "$out"; check "runningboardd passes the answer of pid_resume()" $?
    grep -q 'Received termination request from SpringBoard' "$out"; check "runningboardd passes a termination request" $?
    grep -q 'noise: a line about nothing at all' "$out"; [ $? = 0 ] && bad=1 || bad=0; check "runningboardd does not pass a line of nothing" $bad
    grep -q 'a line about an assertion and nothing else' "$out"; [ $? = 0 ] && bad=1 || bad=0; check "runningboardd does not pass a line with neither word" $bad
    test "$(grep -c '' "$out")" = 6; check "runningboardd passes exactly five lines beside its first (eight lines written)" $?
  fi
done
# v273: without the thread of the phases (the test makes none: PONG_LOGCAP_TEST_NO_PHASES) the mirroring is switched
# off at once and the first line says so; until v272 it stayed on for the life of the process
out=$work/nophases.txt
status=0
PONG_LOGCAP_TEST_NO_PHASES=1 PONG_LOGCAP_TEST_FILE="$out" DYLD_INSERT_LIBRARIES="$work/libpong-logcap.dylib" limited 30 "$work/SpringBoard" 2>"$work/nophases.stderr" || status=$?
echo "== SpringBoard again, with no thread of the phases (v273): exit status ${status:-0}; $(grep -c '' "$out" 2>/dev/null || echo 0) lines in its file; first: $(head -n 1 "$out" 2>/dev/null)"
if [ "$status" = 0 ] && grep -q '^Pong Probe: log v264: capturing the error output of SpringBoard (mode [0-9]*, up to [0-9]* and [0-9]* lines, [0-9]* s, os_log not mirrored; the thread of its phases could not be made)$' "$out" && [ "$(grep -c '' "$out")" = 3 ]; then
  echo "  ok   without a thread of the phases (v273) the mirroring is off at once, the first line says so and the two lines of the policy are passed on"
else
  echo "  FAIL without a thread of the phases (v273) the mirroring is not switched off, or the line does not say so: exit status $status; $(grep -c '' "$out" 2>/dev/null || echo 0) lines; first line: $(head -n 1 "$out" 2>/dev/null)"
  failed=1
fi
exit $failed
