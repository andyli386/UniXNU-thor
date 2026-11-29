#!/bin/bash
# Host test of the display library: under the name backboardd (hooked; the canvas in five situations) and Other
# (untouched).  The library's calls on cfprefsd go to a dictionary of the test program, so the Mac's own preferences
# are not touched; the lines the library reports are collected in a file and read here.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xcrun clang -dynamiclib -fobjc-arc -Os -Wall -Wextra -Werror -DPONG_DISPLAY_HOSTTEST "$here/../display253.c" \
  -framework CoreFoundation -o "$work/libpong-display.dylib"
xcrun clang -fobjc-arc -framework Foundation -framework QuartzCore -Wall -Wextra -Werror "$here/main253.m" -o "$work/backboardd"
cp "$work/backboardd" "$work/Other"
status=0
PONG_DISPLAY_TEST_FILE="$work/Other.txt" DYLD_INSERT_LIBRARIES="$work/libpong-display.dylib" "$work/Other" >"$work/Other.out" 2>"$work/Other.err" || status=$?
echo "== Other: exit status $status; stderr $(wc -c < "$work/Other.err" | tr -d ' ') bytes"
sed 's/^/   /' "$work/Other.out"
test "$status" = 0
test ! -e "$work/Other.txt"
#     the label                         the domain held  what the kernel names   what the test program must find
run() {
  local label="$1" have="$2" canvas="$3" expect="$4" line="$5" status=0 home="$work/$1"
  mkdir -p "$home"
  PONG_DISPLAY_TEST_FILE="$home/backboardd.txt" PONG_DISPLAY_TEST_HAVE="$have" PONG_DISPLAY_TEST_CANVAS="$canvas" \
    PONG_DISPLAY_TEST_EXPECT="$expect" DYLD_INSERT_LIBRARIES="$work/libpong-display.dylib" "$work/backboardd" \
    >"$home/backboardd.out" 2>"$home/backboardd.err" || status=$?
  echo "== backboardd, $label: exit status $status; stderr $(wc -c < "$home/backboardd.err" | tr -d ' ') bytes"
  sed 's/^/   /' "$home/backboardd.out"
  sed 's/^/   /' "$home/backboardd.txt"
  test "$status" = 0
  test "$(grep -c 'the canvas of IOMobileFramebuffer' "$home/backboardd.txt")" = 1
  grep -q -- "$line" "$home/backboardd.txt"
}
run "the stale canvas is removed"              1206x2622 0    none      "was a size (1206x2622) and is now nothing (-1x-1): written through cfprefsd; /chosen thor-display-canvas = 0"
run "a free domain stays free"                 ""        0    none      "already free (the panel's own size)"
run "the iPhone 16 Pro canvas is written"      ""        2622 1206x2622 "was nothing (-1x-1) and is now a size (1206x2622): written through cfprefsd; /chosen thor-display-canvas = 2622"
run "a canvas that is already right is kept"   1206x2622 2622 1206x2622 "already set"
run "another height gets the identity's width" ""        3072 1413x3072 "is now a size (1413x3072): written through cfprefsd; /chosen thor-display-canvas = 3072"
home="$work/the stale canvas is removed"
grep -q "^Pong Probe: display v253: -\[CADisplay bounds\] of CADisplay watched in backboardd; the panel's size is answered for {1206, 2622}$" "$home/backboardd.txt"
test "$(grep -c -- "-\[CADisplay bounds\] on PongStandIn" "$home/backboardd.txt")" = 4
grep -q "call 3 of -\[CADisplay bounds\] on PongStandIn .* native 1920x1080; .* another display: kept$" "$home/backboardd.txt"
# the window server's display: its class and what it says of itself (one line for the answer, two for -bounds; the
# calls the wrapper makes itself are not reported)
grep -q "the window server is watched: -\[CAWindowServer displayWithDisplayId:\] watched, -\[CAWindowServerDisplay bounds\] watched" "$home/backboardd.txt"
grep -q "call 1 of -\[CAWindowServer displayWithDisplayId:\] (1) answered .* of 1$" "$home/backboardd.txt"
grep -q "the window server's display is PongWindowDisplay .* bounds 1206x2622 at 0,0; nativeBounds 1440x3200; nativeSize 1440x3200; scale 3; scales 3,3$" "$home/backboardd.txt"
grep -q "call 1 of -bounds on PongWindowDisplay .* 1206x2622 at 0,0; nativeSize 1440x3200; scale 3$" "$home/backboardd.txt"
test "$(grep -c -- "-bounds on PongWindowDisplay" "$home/backboardd.txt")" = 2
echo "host test of the display library passed"
