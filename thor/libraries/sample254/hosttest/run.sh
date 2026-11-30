#!/bin/bash
# Host test of the library of v254 (this Mac): the library is put into a program whose thread pong.burn runs a chain
# of three calls for nine seconds while another posts the notification pong.storm from one place, the main thread
# runs the main queue and the keyboard's window comes and goes (stand-ins of the test for UIApplication, UIScreen
# and the views); the lines go to the error output and are compared here.  What this script prints is the same on
# every passing run (the package record holds its length); when a check fails, the program's output and the reported
# lines are printed first.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
show() {
  local status=$?
  if [ "$status" != 0 ] && [ -e "$work/err" ]; then
    echo "host test of the library of v254: check failed (exit status $status); the program printed:" >&2
    sed 's/^/   /' "$work/out" >&2 || true
    echo "   and the library reported:" >&2
    sed 's/^/   /' "$work/err" >&2 || true
  fi
  rm -rf "$work"
}
trap show EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror -DPONG_SAMPLE_HOSTTEST "$here/../sample254.c" -lobjc -o "$work/libpong-sample.dylib"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/main.m" -o "$work/hostsample"
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/hostsample" >"$work/out" 2>"$work/err" || status=$?
test "$status" = 0
# the time of each line is not compared
sed -E 's/ at t=[0-9]+ms:/ at t=…ms:/' "$work/err" >"$work/fixed"
fixed="$work/fixed"
has() { grep -F -x -- "$1" "$fixed" >/dev/null; }
count() { grep -F -x -c -- "$1" "$fixed" || true; }

# the library said what it does, under its prefix
has 'Pong Sample: v254: notice: in hostsample: the posts of NSNotificationCenter are counted (3 of 3 ways); a name posted 10 times in a second or more is reported'
has 'Pong Sample: v254: keys: in hostsample: the place of the keyboard'"'"'s window and views is read on the main thread ("w<n>" is a window of the keyboard and "w<n>.<i>" its view i, by class and rectangle in the screen, in points)'
grep -q '^Pong Sample: v254: in hostsample pid [0-9]*: every thread'"'"'s time is read once a second; a second in which the process uses 200 ms or more has the stacks of its 4 busiest threads reported (at most 2000 lines)$' "$fixed"

# seconds busy enough to be looked at (the first second of the burning thread is its first sighting, so not counted):
# each says the time since the library was loaded, the process's processor time and its threads
samples=$(grep -c '^Pong Sample: v254: t=[0-9]*ms: [0-9]*ms of processor time in the last second, [0-9]* threads; sample [0-9]* (a second with 200 ms or more)$' "$fixed")
test "$samples" -ge 4
# the burning thread is the busiest of them: named, with nearly a second of time and its stack, innermost frame
# first: the loop, then the frame the link register names (the function that called it; the two calls between are
# tail calls here), then the frame records down to the start of the thread; every frame by its place in its image
# and by dladdr's name
grep -q '^Pong Sample: v254:   thread 1: id [0-9]* name=pong.burn [0-9]*ms: hostsample+0x[0-9a-f]*!pong_burn_leaf+0x[0-9a-f]* hostsample+0x[0-9a-f]*!burner+0x[0-9a-f]* [A-Za-z_.0-9]*+0x[0-9a-f]*!_pthread_start+0x[0-9a-f]* ' "$fixed"
test "$(grep '^Pong Sample: v254:   thread 1: id [0-9]* name=pong.burn ' "$fixed" | awk '$0 !~ /name=pong.burn (9[0-9][0-9]|1[0-9][0-9][0-9])ms:/ { bad++ } END { print bad + 0 }')" = 0

# the storm: pong.storm was reported with its count in a second and the place in the image it is posted from
grep -q '^Pong Sample: v254: notice: "pong\.storm" posted \([1-9][0-9][0-9]\|[0-9]\{4,\}\) times in the last second (report [1-8] of at most 8 for this name); all names together: [0-9]* posts in the last second; posted from: hostsample+0x[0-9a-f]*!pong_post_site+0x[0-9a-f]*$' "$fixed"
test "$(grep -c '^Pong Sample: v254: notice: "' "$fixed")" -le 60

# the keyboard: the look begins with the sixth second and says so before it touches UIKit; three reports (up, moved,
# gone), each line as the stand-ins' rectangles say, in points of the screen; nothing is said again while nothing changed
head='screen {{0.000,0.000},{480.000,1066.667}} at 3.0000; native {{0.000,0.000},{1440.000,3200.000}} at 3.0000; safe {0.0,0.0,0.0,0.0}'
grep -q '^Pong Sample: v254: keys: the first look begins at t=[0-9]*ms$' "$fixed"
has 'Pong Sample: v254: keys: report 1 at t=…ms: '"$head"'; 2 windows: PongAppWindow{{0.000,0.000},{480.000,1066.667}} *UIRemoteKeyboardWindow{{0.000,820.667},{480.000,246.000}}'
has 'Pong Sample: v254: keys: report 2 at t=…ms: '"$head"'; 2 windows: PongAppWindow{{0.000,0.000},{480.000,1066.667}} *UIRemoteKeyboardWindow{{0.000,820.667},{480.000,246.000}}'
has 'Pong Sample: v254: keys: report 3 at t=…ms: '"$head"'; 1 windows: PongAppWindow{{0.000,0.000},{480.000,1066.667}}'
test "$(grep -c '^Pong Sample: v254: keys: report [0-9]* at t=' "$fixed")" = 3
window='Pong Sample: v254: keys:   window 0 UIRemoteKeyboardWindow {{0.000,820.667},{480.000,246.000}} level 1000000 hidden 0 safe {0.0,0.0,0.0,0.0}; root PongHostRoot'
has 'Pong Sample: v254: keys:   no window of the keyboard is in this process now'
test "$(count "$window")" = 2
has 'Pong Sample: v254: keys:   w0 PongHostRoot {{0.000,820.667},{480.000,246.000}}'
has 'Pong Sample: v254: keys:   w0.0 PongCandidateBar {{0.000,800.667},{480.000,20.000}}'
has 'Pong Sample: v254: keys:   w0.1 PongKeyboardView {{4.500,820.667},{475.500,246.000}}'
has 'Pong Sample: v254: keys:   w0.1.0 PongKey {{14.500,1046.667},{40.000,20.000}}'
has 'Pong Sample: v254: keys:   w0.1 PongKeyboardView {{0.000,820.667},{475.500,246.000}}'
has 'Pong Sample: v254: keys:   w0.1.0 PongKey {{10.000,1046.667},{40.000,20.000}}'
has 'Pong Sample: v254: keys:   w0.13 PongView {{11.000,820.667},{1.000,1.000}}'
has 'Pong Sample: v254: keys:   w0: 8 more views of the root view are not written out'
test "$(grep -c '^Pong Sample: v254: keys: .*no more reports' "$fixed")" = 0

# no line is longer than the channel takes, and every line carries the prefix
test "$(awk '{ if (length($0) > 1000) bad++ } END { print bad + 0 }' "$work/err")" = 0
test "$(grep -vc '^Pong Sample: v254: ' "$work/err")" = 0
echo "== hostsample: exit status 0; the burning thread was the busiest in at least four seconds, with its stack named by each frame's place in its image; the storm of pong.storm was reported with its count and the place it is posted from; the keyboard's window and views were reported as the stand-ins place them, three times, after the line that says the look begins"
echo "host test of the library of v254 passed"
