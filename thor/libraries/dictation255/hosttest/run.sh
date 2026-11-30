#!/bin/bash
# Host test of the dictation guard (this Mac): the library is put into a program whose stand-ins of two classes of
# UIKit count how often they are asked; the counts and the library's lines (on the error output) are compared here
# with what the guard promises.  What this script prints is the same on every passing run.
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
# every kept question reached its stand-in once, the list and the dictionary once; with the argument UIKit was asked
# every time; the first tell went through at once and one followed a second later
sed -E 's/ in hostdictation pid [0-9]+:/ in hostdictation pid N:/; s/came [0-9]+ ms after/came T ms after/' "$work/err" >"$work/fixed"
has_out() { grep -F -x -- "$1" "$work/out" >/dev/null; }
has_err() { grep -F -x -- "$1" "$work/fixed" >/dev/null; }
has_out 'the stand-ins were asked 2, 2, 1, 1 and 1 times, and 300 times with the argument; the connection was told 1 time at once and 2 times in all; wrong answers 0'
# the library said what it does and what it saw, under its prefix (the lines are compared whole, the number of the
# process and the milliseconds apart)
has_err 'Pong Dictation: v255: in hostdictation pid N: 6 of 6 hooks are in place in UIKit (the answers about the dictation language are kept 30000 ms; tells of a changed availability follow one a second)'
has_err 'Pong Dictation: v255: "zh-Hans" enabled for dictation: UIKit'"'"'s answer was no; it is given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: "en-US" enabled for dictation: UIKit'"'"'s answer was yes; it is given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: "en-US" available for dictation: UIKit'"'"'s answer was yes; it is given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: "zh-Hans" available for dictation: UIKit'"'"'s answer was no; it is given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: the device has 2 suggested dictation languages: given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: the device has 2 entries in the dictionary of enabled dictation languages: given again for 30000 ms without asking'
has_err 'Pong Dictation: v255: the device has 1 languages of active dictation for the speech listener: given again for 30000 ms without asking'
# the first tell went through at once and was reported; the second of the fifty was dropped and reported; the tell
# that followed a second later went through and was reported
has_err 'Pong Dictation: v255: tell 1 of a changed dictation availability reaches UIKit (0 dropped before it)'
has_err 'Pong Dictation: v255: a second tell of a changed dictation availability came T ms after the last: it waits, and the later ones follow one a second'
has_err 'Pong Dictation: v255: tell 2 of a changed dictation availability reaches UIKit (49 dropped before it)'
test "$(grep -c '^Pong Dictation: v255: ' "$work/fixed")" = 11
test "$(grep -vc '^Pong Dictation: v255: ' "$work/fixed")" = 0
echo "== hostdictation: exit status 0; each kept question reached the stand-in once and the one with the argument 300 times; the first tell went through at once and one followed a second later; every tell was reported"
echo "host test of the dictation guard passed"
