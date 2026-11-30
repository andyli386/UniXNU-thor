#!/bin/bash
# Host test of the keyboard's width (this Mac): the library is put into a program whose stand-ins of the screen
# traits and of the keyboard's star answer as UIKit did on the phone (414 points for a 480-point screen), and into a
# program that has no class of the keyboard.  The lines go to the error output and are compared here.  What this
# script prints is the same on every passing run.
set -euo pipefail
trap 'echo "host test of the keyboard'"'"'s width: the check that failed (line $LINENO): $BASH_COMMAND" >&2' ERR
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror -DPONG_KBDWIDTH_HOSTTEST "$here/../kbdwidth262.c" -lobjc -o "$work/libpong-keyboard.dylib"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/main.m" -o "$work/hostkeyboard"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/noprobe.m" -o "$work/noprobe"
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-keyboard.dylib" "$work/hostkeyboard" >"$work/out" 2>"$work/err" || status=$?
test "$status" = 0
has_err() { grep -F -x -- "$1" "$work/err" >/dev/null; }
has_out() { grep -F -x -- "$1" "$work/out" >/dev/null; }
# the stand-in was asked six times: the whole keyboard and a narrower one raised to the screen, the floating and the
# split ones left as they were, and the question without traits answered by the original
has_out 'the stand-in was asked 6 times; returned 480, 414, 414, 480, 480 and 414 points wide, 226 high'
has_err 'Pong Keyboard: v262: in hostkeyboard: 1 of 1 methods of the keyboard'"'"'s size are wrapped (the width of the keyboard is raised to the width of the screen when UIKit made it narrower; nothing else is touched)'
has_err 'Pong Keyboard: v262: the keyboard for en_US@sw=QWERTY;hw=Automatic was made 414 by 226 for a screen 480 points wide; 480 by 226 is returned (1)'
has_err 'Pong Keyboard: v262: the keyboard for en_US@sw=QWERTY;hw=Automatic was made 360 by 226 for a screen 480 points wide; 480 by 226 is returned (2)'
has_err 'Pong Keyboard: v262: the keyboard for en_US@sw=QWERTY;hw=Automatic was made 414 by 226 for a screen 480 points wide; 480 by 226 is returned (3)'
# at most three raises are reported, and every line carries the prefix
test "$(grep -c '^Pong Keyboard: v262: ' "$work/err")" = 4
test "$(grep -vc '^Pong Keyboard: v262: ' "$work/err")" = 0
awk '{ if (length($0) > 1000) bad++ } END { exit bad + 0 }' "$work/err"
# the program without the classes of the keyboard: the library is quiet and the program ends well
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-keyboard.dylib" "$work/noprobe" >"$work/out2" 2>"$work/err2" || status=$?
test "$status" = 0
has_out2() { grep -F -x -- "$1" "$work/out2" >/dev/null; }
has_out2 'no class of the keyboard is here; the program ends'
test "$(grep -vc '^Pong Keyboard: v262: ' "$work/err2")" = 0
test "$(grep -c 'Pong Keyboard' "$work/err2")" = 0
echo "== hostkeyboard: exit status 0; the keyboard made 414 points wide for a 480-point screen was returned 480 points wide and so was one made 360, a floating and a split keyboard were left as they were, a question without traits was answered by the original, and three raises were reported; a program without the classes of the keyboard had the library quiet"
echo "host test of the keyboard's width passed"
