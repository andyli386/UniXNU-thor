#!/bin/bash
# Host test of the thread sampler (this Mac): the library is put into a program whose thread pong.burn runs a chain of
# three calls for nine seconds; the lines go to the error output and are compared here.  What this script prints is
# the same on every passing run (the package record holds its length); when a check fails, the program's output and
# the reported lines are printed first.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
show() {
  local status=$?
  if [ "$status" != 0 ] && [ -e "$work/err" ]; then
    echo "host test of the thread sampler: check failed (exit status $status); the program printed:" >&2
    sed 's/^/   /' "$work/out" >&2 || true
    echo "   and the library reported:" >&2
    sed 's/^/   /' "$work/err" >&2 || true
  fi
  rm -rf "$work"
}
trap show EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror -DPONG_SAMPLE_HOSTTEST "$here/../sample253.c" -o "$work/libpong-sample.dylib"
xcrun clang -O1 -Wall -Wextra -Werror "$here/main.c" -o "$work/hostsample"
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/hostsample" >"$work/out" 2>"$work/err" || status=$?
test "$status" = 0
# the library said what it does, under its prefix
grep -q "^Pong Sample: v253: in hostsample pid [0-9]*: every thread's time is read once a second; a second in which the process uses 200 ms or more has the stacks of its 4 busiest threads reported (at most 2000 lines)$" "$work/err"
# seconds busy enough to be looked at (the first second of the burning thread is its first sighting, so not counted):
# each says the time since the library was loaded, the process's processor time and its threads
samples=$(grep -c "^Pong Sample: v253: t=[0-9]*ms: [0-9]*ms of processor time in the last second, [0-9]* threads; sample [0-9]* (a second with 200 ms or more)$" "$work/err")
test "$samples" -ge 4
# the burning thread is the busiest of them: named, with nearly a second of time and its stack, innermost frame
# first: the loop, then the frame the link register names (the function that called it; the two calls between are
# tail calls here), then the frame records down to the start of the thread
grep -q "^Pong Sample: v253:   thread 1: id [0-9]* name=pong.burn [0-9]*ms: hostsample!pong_burn_leaf+0x[0-9a-f]* hostsample!burner+0x[0-9a-f]* [A-Za-z_.0-9]*!_pthread_start+0x[0-9a-f]* " "$work/err"
test "$(grep "^Pong Sample: v253:   thread 1: id [0-9]* name=pong.burn " "$work/err" | awk '$0 !~ /name=pong.burn (9[0-9][0-9]|1[0-9][0-9][0-9])ms:/ { bad++ } END { print bad + 0 }')" = 0
# no line is longer than the channel takes, and every line carries the prefix
test "$(awk '{ if (length($0) > 1000) bad++ } END { print bad + 0 }' "$work/err")" = 0
test "$(grep -vc '^Pong Sample: v253: ' "$work/err")" = 0
echo "== hostsample: exit status 0; the burning thread was the busiest in at least four seconds, with its stack named"
echo "host test of the thread sampler passed"
