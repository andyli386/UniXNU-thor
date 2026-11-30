#!/bin/bash
# Host test of the library of v257 (this Mac): the library is put into a program whose thread pong.burn runs a chain
# of three calls for thirteen seconds while another posts the notification pong.storm from one place, the main thread
# runs the main queue and the keyboard's window and host view are placed and laid out (stand-ins of the test for the
# two classes of the keyboard's views); a second program has none of these classes.  The lines go to the error output
# and are compared here.  What this script prints is the same on every passing run (the package record holds its
# length); when a check fails, the program's output and the reported lines are printed first.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
show() {
  local status=$?
  if [ "$status" != 0 ] && [ -e "$work/err" ]; then
    echo "host test of the library of v257: check failed (exit status $status); the program printed:" >&2
    sed 's/^/   /' "$work/out" >&2 || true
    echo "   and the library reported:" >&2
    sed 's/^/   /' "$work/err" >&2 || true
  fi
  if [ "$status" != 0 ] && [ -e "$work/err2" ]; then
    echo "   the second program printed:" >&2
    sed 's/^/   /' "$work/out2" >&2 || true
    echo "   and the library reported:" >&2
    sed 's/^/   /' "$work/err2" >&2 || true
  fi
  rm -rf "$work"
}
trap show EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror -DPONG_SAMPLE_HOSTTEST "$here/../sample257.c" -lobjc -o "$work/libpong-sample.dylib"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/main.m" -o "$work/hostsample"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/noprobe.m" -o "$work/probless"
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/hostsample" >"$work/out" 2>"$work/err" || status=$?
test "$status" = 0
# the time of each line is not compared
sed -E 's/ at t=[0-9]+ms:/ at t=…ms:/' "$work/err" >"$work/fixed"
fixed="$work/fixed"
has() { grep -F -x -- "$1" "$fixed" >/dev/null; }
count() { grep -F -x -c -- "$1" "$fixed" || true; }

# the library said what it does, under its prefix
has 'Pong Sample: v257: notice: in hostsample: the posts of NSNotificationCenter are counted (3 of 3 ways); a name posted 10 times in a second or more is reported'
has 'Pong Sample: v257: keys: in hostsample: 3 of 4 methods of the keyboard'"'"'s views are wrapped (the views are read 250 ms after UIKit'"'"'s own work: their frame, their bounds and the views below; nothing is asked of UIKit otherwise; at most 10 reports)'
grep -q '^Pong Sample: v257: in hostsample pid [0-9]*: every thread'"'"'s time is read once a second; a second in which the process uses 200 ms or more has the stacks of its 4 busiest threads reported (at most 2000 lines)$' "$fixed"

# seconds busy enough to be looked at (the first second of the burning thread is its first sighting, so not counted):
# each says the time since the library was loaded, the process's processor time and its threads
samples=$(grep -c '^Pong Sample: v257: t=[0-9]*ms: [0-9]*ms of processor time in the last second, [0-9]* threads; sample [0-9]* (a second with 200 ms or more)$' "$fixed")
test "$samples" -ge 4
# the burning thread is the busiest of them: named, with nearly a second of time and its stack, innermost frame
# first: the loop, then the frame the link register names (the function that called it; the two calls between are
# tail calls here), then the frame records down to the start of the thread; every frame by its place in its image
# and by dladdr's name
grep -q '^Pong Sample: v257:   thread 1: id [0-9]* name=pong.burn [0-9]*ms: hostsample+0x[0-9a-f]*!pong_burn_leaf+0x[0-9a-f]* hostsample+0x[0-9a-f]*!burner+0x[0-9a-f]* [A-Za-z_.0-9]*+0x[0-9a-f]*!_pthread_start+0x[0-9a-f]* ' "$fixed"
test "$(grep '^Pong Sample: v257:   thread 1: id [0-9]* name=pong.burn ' "$fixed" | awk '$0 !~ /name=pong.burn (9[0-9][0-9]|1[0-9][0-9][0-9])ms:/ { bad++ } END { print bad + 0 }')" = 0

# the storm: pong.storm was reported with its count in a second and the place in the image it is posted from
grep -q '^Pong Sample: v257: notice: "pong\.storm" posted \([1-9][0-9][0-9]\|[0-9]\{4,\}\) times in the last second (report [1-8] of at most 8 for this name); all names together: [0-9]* posts in the last second; posted from: hostsample+0x[0-9a-f]*!pong_post_site+0x[0-9a-f]*$' "$fixed"
test "$(grep -c '^Pong Sample: v257: notice: "' "$fixed")" -le 60

# the keyboard, passively: said once before the first read; then three reports (the window and the view when they were
# placed, the view again when a view below it was moved), each line as the stand-ins' rectangles say, in points of the
# view above; nothing again while nothing changed; the program's own count of the calls it made
has 'Pong Sample: v257: keys: the views of the keyboard are read for the first time, 250 ms after the last of UIKit'"'"'s changes'
test "$(count 'Pong Sample: v257: keys: the views of the keyboard are read for the first time, 250 ms after the last of UIKit'"'"'s changes')" = 1
window='Pong Sample: v257: keys: report 1 at t=…ms: after the keyboard'"'"'s window was moved: v UIRemoteKeyboardWindow {{0.000,820.667},{480.000,246.000}} {{0.000,0.000},{480.000,246.000}}'
host='Pong Sample: v257: keys: report 2 at t=…ms: after the keyboard'"'"'s host view was moved or laid out: v UIInputSetHostView {{0.000,800.000},{480.000,266.000}} {{0.000,0.000},{480.000,266.000}}'
again='Pong Sample: v257: keys: report 3 at t=…ms: after the keyboard'"'"'s host view was moved or laid out: v UIInputSetHostView {{0.000,800.000},{480.000,266.000}} {{0.000,0.000},{480.000,266.000}}'
bar='Pong Sample: v257: keys:   v.0 PongProbeView {{0.000,0.000},{480.000,20.000}} {{0.000,0.000},{480.000,20.000}}'
key='Pong Sample: v257: keys:   v.1 PongProbeView {{4.500,20.000},{40.000,20.000}} {{0.000,0.000},{40.000,20.000}}'
moved='Pong Sample: v257: keys:   v.1 PongProbeView {{10.000,20.000},{40.000,20.000}} {{0.000,0.000},{40.000,20.000}}'
label='Pong Sample: v257: keys:   v.1.0 PongProbeView {{4.000,4.000},{20.000,10.000}} {{0.000,0.000},{20.000,10.000}}'
has "$window"
has "$host"
has "$again"
test "$(count "$bar")" = 2
test "$(count "$key")" = 1
test "$(count "$moved")" = 1
test "$(count "$label")" = 2
test "$(grep -c '^Pong Sample: v257: keys: report [0-9]* at t=' "$fixed")" = 3
test "$(grep -c '^Pong Sample: v257: keys: .*no more reports' "$fixed")" = 0
grep -q '^the burning thread added [0-9]*; the stand-ins of the keyboard were asked setFrame: 6 times and layoutSubviews 6 times$' "$work/out"

# the program without the classes of the keyboard's views: nothing wrapped, nothing read, ended well
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/probless" >"$work/out2" 2>"$work/err2" || status=$?
test "$status" = 0
has2() { grep -F -x -- "$1" "$work/err2" >/dev/null; }
test "$(grep -F -x -c -- 'probless: no class of the keyboard'"'"'s views is in this process; the program ends' "$work/out2")" = 1
has2 'Pong Sample: v257: keys: in probless: 0 of 4 methods of the keyboard'"'"'s views are wrapped (the views are read 250 ms after UIKit'"'"'s own work: their frame, their bounds and the views below; nothing is asked of UIKit otherwise; at most 10 reports)'
test "$(grep -c 'keys: report\|read for the first time' "$work/err2" || true)" = 0
test "$(grep -vc '^Pong Sample: v257: ' "$work/err2")" = 0

# no line is longer than the channel takes, and every line carries the prefix
test "$(awk '{ if (length($0) > 1000) bad++ } END { print bad + 0 }' "$work/err")" = 0
test "$(grep -vc '^Pong Sample: v257: ' "$work/err")" = 0
echo "== hostsample: exit status 0; the burning thread was the busiest in at least four seconds, with its stack named by each frame's place in its image; the storm of pong.storm was reported with its count and the place it is posted from; the keyboard's window and the host view were read a quarter of a second after the stand-ins placed and laid them out, reported three times as they are, and not again while nothing changed; a program without the classes of the keyboard's views had nothing wrapped and ended well"
echo "host test of the library of v257 passed"
