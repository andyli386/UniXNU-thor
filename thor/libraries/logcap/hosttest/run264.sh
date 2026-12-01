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
    test "$(grep -c '' "$out")" = 5; check "runningboardd passes exactly five lines (eight lines written)" $?
  fi
done
exit $failed
