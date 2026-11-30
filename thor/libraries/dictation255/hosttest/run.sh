#!/bin/bash
# Host test of the dictation guard of v255 (this Mac): the library is put into a program whose stand-ins of two
# classes of UIKit count how often they are asked; the counts and the library's lines (on the error output) are
# compared here with what the guard promises.  What this script prints is the same on every passing run.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
show() {
  local status=$?
  if [ "$status" != 0 ] && [ -e "$work/err" ]; then
    echo "host test of the dictation guard: check failed (exit status $status); the program printed:" >&2
    sed 's/^/   /' "$work/out" >&2 || true
    echo "   and the library reported:" >&2
    sed 's/^/   /' "$work/err" >&2 || true
  fi
  rm -rf "$work"
}
trap show EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror -DPONG_DICTATION_HOSTTEST "$here/../dictation255.c" -lobjc -o "$work/libpong-dictation.dylib"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/main.m" -o "$work/hostdictation"
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-dictation.dylib" "$work/hostdictation" >"$work/out" 2>"$work/err" || status=$?
test "$status" = 0
# each question was asked once per language, the list once; the first tell went through at once and one followed a second later
sed -E 's/^Pong Dictation: v255: in hostdictation pid [0-9]+:/Pong Dictation: v255: in hostdictation pid N:/' "$work/err" >"$work/fixed"
has_out() { grep -F -x -- "$1" "$work/out" >/dev/null; }
has_err() { grep -F -x -- "$1" "$work/fixed" >/dev/null; }
has_out 'the stand-ins were asked 2, 2 and 1 times; the connection was told 1 time at once and 2 times in all; wrong answers 0'
# the library said what it does and what it saw, under its prefix (the lines are compared whole, the number of the process apart)
has_err 'Pong Dictation: v255: in hostdictation pid N: 4 of 4 hooks are in place in UIKit (the answers about the dictation language are kept 30000 ms; tells of a changed availability follow one a second)'
has_err 'Pong Dictation: v255: "zh-Hans" enabled for dictation: UIKit'"'"'s answer was no; it is given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: "en-US" enabled for dictation: UIKit'"'"'s answer was yes; it is given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: "en-US" available for dictation: UIKit'"'"'s answer was yes; it is given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: "zh-Hans" available for dictation: UIKit'"'"'s answer was no; it is given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: the device has 2 suggested dictation languages: given again for 30000 ms without asking'
grep -q '^Pong Dictation: v255: a second tell of a changed dictation availability came [0-9]* ms after the last: it waits, and the later ones follow one a second$' "$work/err"
test "$(grep -c '^Pong Dictation: v255: ' "$work/err")" = 7
test "$(grep -vc '^Pong Dictation: v255: ' "$work/err")" = 0
echo "== hostdictation: exit status 0; the stand-ins were asked once per language and once for the list; the first tell went through at once and one followed a second later"
echo "host test of the dictation guard passed"
