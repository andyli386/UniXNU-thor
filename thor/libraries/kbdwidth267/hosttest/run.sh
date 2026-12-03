#!/bin/bash
# Host test of the keyboard's width and of its lists (this Mac): the library is put into a program whose stand-ins of
# the screen traits and of the keyboard's star answer as UIKit did on the phone (414 points for a 480-point screen),
# into a program that has no class of the keyboard, and into a program whose store stands in for the preferences,
# filled as the phone's were at the end of its boot on v266 (the calls into CoreFoundation are the test's: this Mac's
# preferences are never touched).  The lines go to the error output and are compared here.  What this script prints
# is the same on every passing run.
set -euo pipefail
trap 'echo "host test of the keyboard'"'"'s width: the check that failed (line $LINENO): $BASH_COMMAND" >&2' ERR
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror -DPONG_KBDWIDTH_HOSTTEST -fno-autolink "$here/../kbdwidth267.c" "$here/../dock.m" -lobjc -framework CoreFoundation -o "$work/libpong-keyboard.dylib"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/main.m" -o "$work/hostkeyboard"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/noprobe.m" -o "$work/noprobe"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/lists.m" -o "$work/lists"
xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/dock.m" -o "$work/dock"
DYLD_INSERT_LIBRARIES="$work/libpong-keyboard.dylib" "$work/dock" >"$work/dock.out" 2>"$work/dock.err"
grep -F 'PASS: both edges' "$work/dock.out"
test "$(grep -c 'dock v283: placed' "$work/dock.err")" = 2
grep -F 'dock v284: native-action' "$work/dock.err" >/dev/null
grep -F 'dock v284: routed' "$work/dock.err" >/dev/null
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-keyboard.dylib" "$work/hostkeyboard" >"$work/out" 2>"$work/err" || status=$?
test "$status" = 0
has_err() { grep -F -x -- "$1" "$work/err" >/dev/null; }
has_out() { grep -F -x -- "$1" "$work/out" >/dev/null; }
# the stand-in was asked six times: the whole keyboard and a narrower one raised to the screen, the floating and the
# split ones left as they were, and the question without traits answered by the original
has_out 'the stand-in was asked 6 times; returned 480, 414, 414, 480, 480 and 414 points wide, 226 high'
has_err 'Pong Keyboard: v267: in hostkeyboard: 1 of 1 methods of the keyboard'"'"'s size are wrapped (the width of the keyboard is raised to the width of the screen when UIKit made it narrower; nothing else is touched)'
has_err 'Pong Keyboard: v267: the keyboard for en_US@sw=QWERTY;hw=Automatic was made 414 by 226 for a screen 480 points wide; 480 by 226 is returned (1)'
has_err 'Pong Keyboard: v267: the keyboard for en_US@sw=QWERTY;hw=Automatic was made 360 by 226 for a screen 480 points wide; 480 by 226 is returned (2)'
has_err 'Pong Keyboard: v267: the keyboard for en_US@sw=QWERTY;hw=Automatic was made 414 by 226 for a screen 480 points wide; 480 by 226 is returned (3)'
# at most three raises are reported, and every line carries the prefix
test "$(grep -c '^Pong Keyboard: v267: ' "$work/err")" = 4
test "$(grep -vc '^Pong Keyboard: v267: ' "$work/err")" = 0
awk '{ if (length($0) > 1000) bad++ } END { exit bad + 0 }' "$work/err"
# the program without the classes of the keyboard: the library is quiet and the program ends well
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-keyboard.dylib" "$work/noprobe" >"$work/out2" 2>"$work/err2" || status=$?
test "$status" = 0
has_out2() { grep -F -x -- "$1" "$work/out2" >/dev/null; }
has_out2 'no class of the keyboard is here; the program ends'
test "$(grep -vc '^Pong Keyboard: v267: ' "$work/err2")" = 0
test "$(grep -c 'Pong Keyboard' "$work/err2")" = 0
# v267 and v268: the lists of keyboards.  The store of the test holds what the phone's preferences held at the end of
# its boot on v266.  Another process than backboardd and SpringBoard touches nothing; backboardd (v268: it starts before
# the keyboard's own process) makes three names present (one in AppleKeyboards, one in KeyboardsCurrentAndNext, one in
# KeyboardLayoutLastUsedForKeyboard), writes both domains and posts the three notifications; SpringBoard does the same
# on the same values; a second check writes nothing.  A name alone is made present; names that are not the
# ten-key Pinyin stay (another layout of the language, the same layout of another language), numbers in a list and
# in a dictionary stay; when a domain cannot be written the line says so.
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-keyboard.dylib" "$work/lists" >"$work/out3" 2>"$work/err3" || status=$?
test "$status" = 0
diff "$here/lists.expected" "$work/out3" >/dev/null
diff "$here/lists.err.expected" "$work/err3" >/dev/null
test "$(grep -c 'the lists of keyboards' "$work/err3")" = 6
awk '{ if (length($0) > 1000) bad++ } END { exit bad + 0 }' "$work/err3"
echo "== lists: exit status 0; as another process than backboardd and SpringBoard nothing was touched; as backboardd and as SpringBoard 3 names were made to name the Pinyin layout that is here (1, 1, 1, 0, 0), 2 of 2 domains written, 3 notifications posted, and nothing at the second check; a name alone was made present; names that are not the ten-key Pinyin, numbers and a dictionary's other values stayed; a domain that could not be written was counted as such"
echo "host test of the keyboard's width and lists passed"
