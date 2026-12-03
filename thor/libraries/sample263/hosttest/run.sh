#!/bin/bash
# Host test of the library of v263 (this Mac): the library is put into a program whose thread pong.burn runs a chain
# of three calls for thirteen seconds while another posts the notification pong.storm from one place, the main thread
# runs the main queue, the keyboard's window and host view are placed and laid out (stand-ins of the test for the two
# classes of the keyboard's host views), and the layout of the keyboard itself is shown with its input mode, sized,
# laid out, hit-tested and changed (stand-ins of UIKeyboardLayoutStar, of the screen traits, of an input mode and of
# what the star reads, as in the application that shows the keyboard); the question to MobileGestalt is read with the
# answers of the test (a dictionary, a number and data), the width of the keyboard is raised to the screen'"'"'s, the
# keyplanes asked for are written out, what a call into the kernel costs is measured, and so is the cost of a change of
# thread (a thread that only runs in user mode is stopped, another is woken while threads of the lowest priority run); the
# next input mode the globe takes is read from the controller of the input modes; the test of v263 (a thread ends between the listing of the
# threads and the watch: no watch is kept, and no port the library has no right to is named: the program asks for the guard exceptions iOS
# delivers and ends with status 77 if one comes).  Three other programs have none of these classes, end by an
# exception whose reason is in Chinese and that nothing catches, and end by a call of abort.  The lines go to the
# error output and are compared here.  What this script prints is the same on every passing run; when a check fails,
# the program's output and the reported lines are printed first.
# v269 and v270: three programs more.  The switcher of the globe (switcher.m: stand-ins of the controller of the input modes
# with the lists of v268, of the switcher whose list lacks the Chinese keyboard, and of the star of the keyboard, whose
# touch-up of the globe key the library says).  The live wallpaper of the lock screen (MercuryPosterExtension.m: a
# stand-in of a display link of another name, whose frame rate range the library holds at 10 a second).  And the look
# again (late.m: the class of the switcher is made at run time two seconds in; the library wraps it in a later look and
# does not wrap the star a second time).
# v273: the program of the look again lives fourteen seconds, until the library has measured in it the cost of a call into
# the kernel (at the twelfth tick): its line names the process, which until v272 the look again had written over with
# "again".  And a seventh program (hostile.m, four modes) ends by what Apple's own exceptions never carry: a key that
# compares not under a false error whose domain is a number, sixteen long entries, a userInfo that is an array, an
# object that is no exception.  Every object is asked first (an exception thrown in the handler of one ends the process
# without a line), at most three lines are given to a userInfo, and the program still ends by SIGABRT.
set -euo pipefail
trap 'echo "host test of the library of v263: the check that failed (line $LINENO): $BASH_COMMAND" >&2' ERR
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
# a check in a function is not reached by the trap above: the function says the line it does not find
missing() { echo "host test of the library of v263: the check that failed: this line is not in $1: $2" >&2; return 1; }
show() {
  local status=$?
  for f in out err out2 err2 out3 err3 out4 err4 out5 err5 out6 err6 out7 err7 out8 err8; do
    if [ "$status" != 0 ] && [ -e "$work/$f" ]; then
      echo "host test of the library of v263: check failed (exit status $status); $f:" >&2
      sed 's/^/   /' "$work/$f" | tail -n 60 >&2 || true
    fi
  done
  rm -rf "$work"
}
trap show EXIT
xcrun clang -dynamiclib -Os -Wall -Wextra -Werror -DPONG_SAMPLE_HOSTTEST "$here/../sample263.c" -lobjc -framework CoreFoundation -o "$work/libpong-sample.dylib"
for program in main noprobe crash-exception crash-abort switcher MercuryPosterExtension late hostile; do
  # the program of main.m is called hostsample: its image names its frames
  xcrun clang -fobjc-arc -O1 -Wall -Wextra -Werror -framework Foundation "$here/$program.m" -o "$work/$([ "$program" = main ] && echo hostsample || echo "$program")"
done
# v273: the program of the look again runs its fourteen seconds in the background while the others run
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/late" >"$work/out7" 2>"$work/err7" &
late_pid=$!
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/hostsample" >"$work/out" 2>"$work/err" || status=$?
test "$status" = 0
# the time of each line is not compared
sed -E 's/ at t=[0-9]+ms/ at t=…ms/g; s/\(hit [0-9]+ at/(hit N at/' "$work/err" >"$work/fixed"
fixed="$work/fixed"
has() { grep -F -x -- "$1" "$fixed" >/dev/null || missing "the lines of the main program" "$1"; }
count() { grep -F -x -c -- "$1" "$fixed" || true; }

# the library said what it does, under its prefix
has 'Pong Sample: v263: notice: in hostsample: the posts of NSNotificationCenter are counted (3 of 3 ways); a name posted 10 times in a second or more is reported'
has 'Pong Sample: v263: keys: in hostsample: 3 of 4 methods of the keyboard'"'"'s views are wrapped (the views are read 250 ms after UIKit'"'"'s own work: their frame, their bounds and the views below; nothing is asked of UIKit otherwise; at most 10 reports)'
has 'Pong Sample: v263: keys: in hostsample: 11 of 11 methods of the keyboard are wrapped (read after UIKit'"'"'s own work: the traits of the screen, the size of the keyboard with its width raised to the screen'"'"'s, the keyplanes asked for, the input mode, the frames of the views, the keyplane changes, the keys hit, the next input mode the globe takes)'
has 'Pong Sample: v263: an abort of this process will say its frames (a handler of SIGABRT; one of uncaught exceptions is chained over the handler in place)'
grep -q '^Pong Sample: v263: in hostsample pid [0-9]*: every thread'"'"'s time is read once a second; after a second in which the process uses 200 ms or more its 4 busiest threads get sixteen looks each in the next second, at chance instants, tallied by place (at most 2000 lines)$' "$fixed"

# seconds busy enough to be looked at (the first second of the burning thread is its first sighting, so not counted):
# each says the time since the library was loaded, the process's processor time and its threads
samples=$(grep -c '^Pong Sample: v263: t=[0-9]*ms: [0-9]*ms of processor time in the last second, [0-9]* threads; sample [0-9]* (a second with 200 ms or more)$' "$fixed")
test "$samples" -ge 9
# the burning thread is the busiest of them: named, with nearly a second of time in each second it was looked at,
# sixteen looks in it at chance instants, never stopped for as much as a millisecond, and its places (the four innermost frames, by their
# place in the image and by dladdr's name); the whole stack of the first place follows.  The first sample tells no
# thread: no look was taken before it.
looks='name=pong.burn [0-9]+ms in the second looked at (user [0-9]+, system [0-9]+): 16 looks \(the thread was stopped for at most [0-9]+ us at a time\): ([1-9]|1[0-6])x '
chain='hostsample\+0x[0-9a-f]*!pong_burn_leaf\+0x[0-9a-f]* <- hostsample\+0x[0-9a-f]*!burner\+0x[0-9a-f]* <- libsystem_pthread\.dylib\+0x[0-9a-f]*!_pthread_start\+0x[0-9a-f]* <- libsystem_pthread\.dylib\+0x[0-9a-f]*!thread_start\+0x[0-9a-f]*'
threads=$(grep -c '^Pong Sample: v263:   thread 1: id [0-9]* ' "$fixed")
test "$threads" -ge 8
test "$(grep '^Pong Sample: v263:   thread 1: id [0-9]* ' "$fixed" | awk '$0 !~ /name=pong\.burn [0-9]+ms in the second looked at \(user [0-9]+, system [0-9]+\): 16 looks \(the thread was stopped for at most [0-9]+ us at a time\): ([1-9]|1[0-6])x / { bad++ } END { print bad + 0 }')" = 0
test "$(grep '^Pong Sample: v263:   thread 1: id [0-9]* ' "$fixed" | awk '$0 !~ /name=pong\.burn [0-9]+ms in the second looked at \(user [0-9]+, system [0-9]+\): 16 looks \(the thread was stopped for at most [0-9]+ us at a time\): ([1-9]|1[0-6])x hostsample\+0x[0-9a-f]*!pong_burn_leaf\+0x[0-9a-f]* <- hostsample\+0x[0-9a-f]*!burner\+0x[0-9a-f]* <- libsystem_pthread\.dylib\+0x[0-9a-f]*!_pthread_start\+0x[0-9a-f]* <- libsystem_pthread\.dylib\+0x[0-9a-f]*!thread_start\+0x[0-9a-f]*/ { bad++ } END { print bad + 0 }')" = 0
# nearly a second of time in every second looked at, and never a stop of as much as a millisecond (with a call into
# the kernel for every frame record, a thread of v258 stayed stopped for a quarter of a second and more at some samples)
test "$(grep '^Pong Sample: v263:   thread 1: id [0-9]* ' "$fixed" | awk '{ split($0, w, /[ ()=:]+|ms /); for (i = 1; i < 20; i++) { if (w[i] == "in" && w[i + 1] == "the" && w[i + 2] == "second" && w[i - 1] + 0 < 500) bad++; if (w[i] == "at" && w[i + 1] == "user" && w[i + 2] + 0 < w[i + 4] + 0) bad++ } } END { print bad + 0 }')" = 0
# a second place, when there is one, is told after the first with its own count
test "$(grep '^Pong Sample: v263:   thread 1: id .*; ' "$fixed" | awk '$0 !~ /: ([1-9]|1[0-6])x hostsample\+0x[0-9a-f]*!pong_burn_leaf\+0x[0-9a-f]* <- hostsample\+0x[0-9a-f]*!burner\+0x[0-9a-f]* <- libsystem_pthread\.dylib\+0x[0-9a-f]*!_pthread_start\+0x[0-9a-f]* <- libsystem_pthread\.dylib\+0x[0-9a-f]*!thread_start\+0x[0-9a-f]*; ([1-9]|1[0-6])x / { bad++ } END { print bad + 0 }')" = 0
stack='^Pong Sample: v263:   thread 1: stack of the first place: hostsample\+0x[0-9a-f]*!pong_burn_leaf\+0x[0-9a-f]* hostsample\+0x[0-9a-f]*!burner\+0x[0-9a-f]* libsystem_pthread\.dylib\+0x[0-9a-f]*!_pthread_start\+0x[0-9a-f]* libsystem_pthread\.dylib\+0x[0-9a-f]*!thread_start\+0x[0-9a-f]*$'
test "$(grep -Ec "$stack" "$fixed")" = "$threads"
# A sampling window may also include a helper such as pong.poster. Each reported
# slot must have exactly one summary and its matching stack in the same window.
awk '
  /^Pong Sample: v263: t=[0-9]+ms:/ {
    if (pending) exit 1
    window++; lastSlot = 0
  }
  /^Pong Sample: v263:   thread / {
    if (!window || $5 !~ /^[1-4]:$/) exit 1
    slot = $5 + 0
    if ($6 == "id" && $7 ~ /^[0-9]+$/ && !pending && slot > lastSlot) {
      pending = slot
    } else if ($6 == "stack" && $7 == "of" && $8 == "the" && $9 == "first" &&
               $10 == "place:" && NF > 10 && pending == slot) {
      lastSlot = slot; pending = 0; pairs++
    } else {
      exit 1
    }
  }
  END { if (pending || !pairs) exit 1 }
' "$fixed"
test "$(grep -c '^Pong Sample: v263: t=[0-9]*ms: ' "$fixed")" = "$threads"
# the library's own thread is never one of the threads looked at: a thread that suspends itself stays suspended
test "$(grep '^Pong Sample: v263:   thread ' "$fixed" | awk '/!(sampler|look|watch|tick|emit|emit_line|report_thread)\+0x/ { bad++ } END { print bad + 0 }')" = 0

# the storm: pong.storm was reported with its count in a second and the place in the image it is posted from
grep -q '^Pong Sample: v263: notice: "pong\.storm" posted \([1-9][0-9][0-9]\|[0-9]\{4,\}\) times in the last second (report [1-8] of at most 8 for this name); all names together: [0-9]* posts in the last second; posted from: hostsample+0x[0-9a-f]*!pong_post_site+0x[0-9a-f]*$' "$fixed" || \
grep -q '^Pong Sample: v263: notice: "pong\.storm" posted \([1-9][0-9][0-9]\|[0-9]\{4,\}\) times in the last second (report [1-8] of at most 8 for this name); all names together: [0-9]* posts in the last second; posted from: main+0x[0-9a-f]*!pong_post_site+0x[0-9a-f]*$' "$fixed"
test "$(grep -c '^Pong Sample: v263: notice: "' "$fixed")" -le 60

# the keyboard itself, in the application that shows it: the reference size of the screen is asked of GraphicsServices
# and MobileGestalt, not of UIKit (at the first traits, the first size and the first show: three times); the traits
# UIKit made for a keyboard; the size it computes for an input mode; the show with its input mode; the views after the
# layout (with the views below the star and below its keyplane view); the key a touch finds; the change of keyplane,
# with its context; the views again when the names changed, and not again while nothing changed
has 'Pong Sample: v263: keys: GraphicsServices and MobileGestalt are asked for the reference size of the screen (not UIKit)'
# asked once, after the line of the keyboard, and read with the answers of the test: the canvas sizes come as data
has 'Pong Sample: v263: keys: on this Mac the answers are the test'"'"'s: a dictionary, a number and data'
has 'Pong Sample: v263: keys: MobileGestalt in this process: main-screen-width 1440, main-screen-height 3200, main-screen-scale 3.000; MainScreenCanvasSizes holds 16 bytes (1 pairs read): 1440.0x3200.0 -1.0x-1.0 -1.0x-1.0 -1.0x-1.0'
test "$(grep -c 'keys: GraphicsServices and MobileGestalt are asked\|keys: on this Mac the answers\|keys: MobileGestalt in this process' "$fixed")" = 3
has 'Pong Sample: v263: keys: UIKit made the traits of the screen for a keyboard (1): bounds {{0.000,0.000},{480.000,246.000}}, keyboard width 480.000, idiom 0, orientation 1, split 0, floating 0, linear 1; the screen is of class UIRemoteKeyboardWindow'
has 'Pong Sample: v263: keys: the size of the keyboard for an input mode (1): 414.000 by 243.000 (returned 480.000 by 243.000), for keyboard type 0, asked of class UIKeyboardLayoutStar; the input mode zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US; the traits: bounds {{0.000,0.000},{480.000,246.000}}, keyboard width 480.000, idiom 0, orientation 1, split 0, floating 0, linear 1'
# the width of the keyboard's container: 414 as the device's class gives it, raised to the screen's 480
has 'Pong Sample: v263: keys: the default size of the keyboard for orientation 1 is 414 by 226; the screen is 480 points wide, and 480 by 226 is returned (the width of the screen)'
has 'Pong Sample: v263: keys: the keyboard is shown (1 at t=…ms) with the input mode zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US; the star is of class UIKeyboardLayoutStar and named iPhone-PortraitChoco-Pinyin10-Simplified'
has 'Pong Sample: v263: keys: the keyboard is shown with the screen traits UIKit made: bounds {{0.000,0.000},{480.000,246.000}}, keyboard width 480.000, idiom 0, orientation 1, split 0, floating 0, linear 1; the star'"'"'s name iPhone-PortraitChoco-Pinyin10-Simplified; its keyplane Pinyin10-Simplified'
# each of the three is said once (the stand-in asks for the size once)
test "$(grep -c 'keys: UIKit made the traits of the screen\|keys: the size of the keyboard for an input mode\|keys: the keyboard is shown (' "$fixed")" = 3
# what the star is asked for: at its making, and when the stand-in changes the keyplane
has 'Pong Sample: v263: keys: the keyboard is asked (ask 1 at t=…ms) for the keyplane "Pinyin10-Simplified"; it held "" and holds "Pinyin10-Simplified"'
has 'Pong Sample: v263: keys: the keyboard is asked (ask 2 at t=…ms) for the keyplane "Number-Simplified"; it held "Pinyin10-Simplified" and holds "Number-Simplified"'
test "$(grep -c 'keys: the keyboard is asked (ask ' "$fixed")" = 2
# the globe: the next input mode asked of the controller, with its lists (two lines; the numbers of the ask and of the time are fixed above)
has 'Pong Sample: v263: keys: the next input mode is asked of the controller (ask 1 at t=…ms; the preference is updated 0; emoji skipped 1): the keyboard holds en_US@sw=QWERTY;hw=Automatic; enabled: zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic, emoji@sw=Emoji; active: zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic, emoji@sw=Emoji'
has 'Pong Sample: v263: keys:   active and selectable: en_US@sw=QWERTY;hw=Automatic, emoji@sw=Emoji; last used zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US; next to use zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US; the next taken is zh_Hans-Pinyin@sw=Pinyin10-Simplified;hw=US'
test "$(grep -c 'the next input mode is asked of the controller' "$fixed")" = 1
# what a call into the kernel costs in this process, measured once (the numbers are not compared)
grep -q '^Pong Sample: v263: cost of a call in hostsample (wall us and processor us for one call): getpid [0-9.]*/[0-9.]*; sysctlbyname [0-9.]*/[0-9.]*; a message sent and received by itself [0-9.]*/[0-9.]*; thread_info of itself [0-9.]*/[0-9.]*; a sleep of 200 us [0-9.]*/[0-9.]*; the wake of another thread and its answer [0-9.]*/[0-9.]*; the other thread used [0-9.]* us a round$' "$fixed"
test "$(grep -c 'cost of a call' "$fixed")" = 1
# the cost of a change of thread in this process, measured once: a thread that only runs in user mode stopped twenty
# times on this Mac, at least fifteen of the twenty stops finding it in user code, also with eight threads of the lowest
# priority running (the clock it reads now and then calls into the kernel of its own); the wake
# of another thread with and without them; and the time of this thread as the kernel counts it (two milliseconds in user
# mode are the user's; the numbers are otherwise not compared)
test "$(grep -c 'cost of a dispatch' "$fixed")" = 1
test "$(grep '^Pong Sample: v263: cost of a dispatch in hostsample: ' "$fixed" | awk '$0 !~ /^Pong Sample: v263: cost of a dispatch in hostsample: a thread that only runs in user mode was stopped [0-9]+ times of 20 \(thread_suspend returned after a median of [0-9]+ us and at most [0-9]+ us; [0-9]+ of the stops found it in user code, the first at [^;)]+; the thread used -?[0-9]+ us of user time and -?[0-9]+ of kernel time\)[^;]*, and [0-9]+ times while [0-9]+ threads run at the lowest priority of service \(median [0-9]+ us, at most [0-9]+ us; [0-9]+ in user code, the first at [^;)]+\)[^;]*; a thread woken answers after a median of [0-9]+ us \(at most [0-9]+ us\) and with those threads running after a median of [0-9]+ us \(at most [0-9]+ us\); time as the kernel counts it for this thread: 2 ms in user mode were -?[0-9]+ us of user time and -?[0-9]+ of kernel time, and 500 calls of sysctlbyname -?[0-9]+ and -?[0-9]+$/ { bad++ } END { print bad + 0 }')" = 0
grep -q '^Pong Sample: v263: cost of a dispatch in hostsample: a thread that only runs in user mode was stopped 20 times of 20 (thread_suspend returned after a median of [0-9]* us and at most [0-9]* us; [0-9]* of the stops found it in user code, the first at [^;)]*; the thread used [0-9-]* us of user time and [0-9-]* of kernel time), and 20 times while 8 threads run at the lowest priority of service (median [0-9]* us, at most [0-9]* us; [0-9]* in user code, the first at [^;)]*); a thread woken answers after a median of [0-9]* us (at most [0-9]* us) and with those threads running after a median of [0-9]* us (at most [0-9]* us); ' "$fixed"
# at least eight of the twenty stops made with the process otherwise quiet find the thread in user code (the clock the
# spinner reads now and then calls into the kernel of its own on this Mac)
grep '^Pong Sample: v263: cost of a dispatch in hostsample: ' "$fixed" | awk '{ for (i = 1; i < NF; i++) { if ($(i + 1) == "of" && $(i + 2) == "the" && $(i + 3) == "stops") { a = $i } if ($(i + 1) == "in" && $(i + 2) == "user" && $(i + 3) == "code,") { b = $i } } } END { exit !(a >= 8) }'
grep '^Pong Sample: v263: cost of a dispatch in hostsample: ' "$fixed" | awk '{ for (i = 1; i < NF; i++) { if ($i == "were") { u = $(i + 1); k = $(i + 7) } } } END { exit !(u >= 1500 && u <= 6000 && k <= 400) }'
# the test of v263: a thread that ended between the listing of the threads and the watch keeps no watch (the program
# asked for the mach port guard exceptions iOS delivers: had the library named the port it had no right to, the program
# would have ended with status 77 and a line of its listener instead of the burning thread's)
has 'Pong Sample: v263: notice: the test of v263: a thread ended between the listing of the threads and the watch; 0 watches were kept for it'
test "$(grep -c 'the test of v263' "$fixed")" = 1
grep -q '^the burning thread added [0-9]*;' "$work/out" && ! grep -q 'guard exception came to the test' "$work/out"
# the question comes after the first line of the keyboard, never before
awk '/keys: GraphicsServices and MobileGestalt are asked/ { asked = NR } /keys: MobileGestalt in this process/ { read = NR } /keys: UIKit made the traits of the screen for a keyboard/ { traits = NR } END { exit !(asked && read && traits && traits < asked && asked < read) }' "$fixed"
star='Pong Sample: v263: keys: report 2 at t=…ms: the keyboard'"'"'s views as UIKit laid them out: the star UIKeyboardLayoutStar {{0.000,6.000},{480.000,260.000}} {{0.000,0.000},{480.000,260.000}}'
# the first report of the star has the number of the host view's report of that moment (both count "report N")
grep -q '^Pong Sample: v263: keys: report 1 at t=…ms: the keyboard'"'"'s views as UIKit laid them out: the star UIKeyboardLayoutStar {{0.000,6.000},{480.000,260.000}} {{0.000,0.000},{480.000,260.000}}$' "$fixed"
has "$star"
test "$(grep -c 'the keyboard'"'"'s views as UIKit laid them out: the star UIKeyboardLayoutStar' "$fixed")" = 2
above='Pong Sample: v263: keys:   above UIInputSetHostView {{0.000,800.000},{480.000,266.000}} {{0.000,0.000},{480.000,266.000}}'
higher='Pong Sample: v263: keys:   above UIRemoteKeyboardWindow {{0.000,820.667},{480.000,246.000}}'
window='Pong Sample: v263: keys:   window UIRemoteKeyboardWindow {{0.000,820.667},{480.000,246.000}} {{0.000,0.000},{480.000,246.000}}'
plane='Pong Sample: v263: keys:   keyplane view PongProbeView {{0.000,0.000},{480.000,260.000}} {{0.000,0.000},{480.000,260.000}} (width over bounds 1.0000)'
for line in "$above" "$higher" "$window" "$plane"; do test "$(count "$line")" = 2; done
test "$(count 'Pong Sample: v263: keys:   names iPhone-PortraitChoco-Pinyin10-Simplified Pinyin10-Simplified')" = 1
test "$(count 'Pong Sample: v263: keys:   names iPhone-PortraitChoco-Pinyin10-Simplified Number-Simplified')" = 1
test "$(count 'Pong Sample: v263: keys: the keyboard'"'"'s own views are read for the first time, after UIKit laid them out (their frame, their bounds and the views above them)')" = 1
below_star='Pong Sample: v263: keys:   below the star: 0 PongProbeView {{2.000,3.000},{100.000,20.000}}'
below_bar='Pong Sample: v263: keys:   below the keyplane view: 0 PongProbeView {{0.000,0.000},{480.000,45.000}}'
below_key='Pong Sample: v263: keys:   below the keyplane view: 1 TUIKey {{0.000,210.000},{44.000,44.000}} "123"'
for line in "$below_star" "$below_bar" "$below_key"; do test "$(count "$line")" = 2; done
test "$(grep -c 'keys:   below the ' "$fixed")" = 6
hit='Pong Sample: v263: keys: a touch (hit N at t=…ms) at 10.0,220.0 finds the key "123" of class TUIKey, whose frame is {{0.0,210.0},{44.0,44.0}}'
test "$(count "$hit")" = 2
test "$(grep -c 'finds the key' "$fixed")" = 2
has 'Pong Sample: v263: keys: the keyboard changes its keyplane (change 1 at t=…ms): was Pinyin10-Simplified, is Number-Simplified; asked for Number-Simplified of class TUIKeyplane'
has 'Pong Sample: v263: keys: the keyplane changed with a context (1): now Number-Simplified; the context'"'"'s size 480.000x216.000; the size changed 1; self-sizing changed 0'

# the keyboard in the application, passively: said once before the first read; then three reports (the window and the
# view when they were placed, the view again when a view below it was moved), each line as the stand-ins' rectangles
# say, in points of the view above; nothing again while nothing changed
has 'Pong Sample: v263: keys: the views of the keyboard are read for the first time, 250 ms after the last of UIKit'"'"'s changes'
test "$(grep -c '^Pong Sample: v263: keys: report [0-9]* at t=…ms: after ' "$fixed")" = 3
hostwin='Pong Sample: v263: keys: report 1 at t=…ms: after the keyboard'"'"'s window was moved: v UIRemoteKeyboardWindow {{0.000,820.667},{480.000,246.000}} {{0.000,0.000},{480.000,246.000}}'
host='Pong Sample: v263: keys: report 2 at t=…ms: after the keyboard'"'"'s host view was moved or laid out: v UIInputSetHostView {{0.000,800.000},{480.000,266.000}} {{0.000,0.000},{480.000,266.000}}'
again='Pong Sample: v263: keys: report 3 at t=…ms: after the keyboard'"'"'s host view was moved or laid out: v UIInputSetHostView {{0.000,800.000},{480.000,266.000}} {{0.000,0.000},{480.000,266.000}}'
has "$hostwin"
has "$host"
has "$again"
has 'Pong Sample: v263: keys:   v.0 UIInputSetHostView {{0.000,800.000},{480.000,266.000}} {{0.000,0.000},{480.000,266.000}}'
bar='Pong Sample: v263: keys:   v.0 PongProbeView {{0.000,0.000},{480.000,20.000}} {{0.000,0.000},{480.000,20.000}}'
key='Pong Sample: v263: keys:   v.1 PongProbeView {{4.500,20.000},{40.000,20.000}} {{0.000,0.000},{40.000,20.000}}'
moved='Pong Sample: v263: keys:   v.1 PongProbeView {{10.000,20.000},{40.000,20.000}} {{0.000,0.000},{40.000,20.000}}'
label='Pong Sample: v263: keys:   v.1.0 PongProbeView {{4.000,4.000},{20.000,10.000}} {{0.000,0.000},{20.000,10.000}}'
starline='Pong Sample: v263: keys:   v.0.2 UIKeyboardLayoutStar {{0.000,6.000},{480.000,260.000}} {{0.000,0.000},{480.000,260.000}}'
starhost='Pong Sample: v263: keys:   v.2 UIKeyboardLayoutStar {{0.000,6.000},{480.000,260.000}} {{0.000,0.000},{480.000,260.000}}'
test "$(count "$bar")" = 2
test "$(count "$key")" = 1
test "$(count "$moved")" = 1
test "$(count "$label")" = 2
test "$(count "$starline")" = 1
test "$(count "$starhost")" = 2
test "$(grep -c '^Pong Sample: v263: keys: .*no more reports' "$fixed")" = 0
grep -q '^the burning thread added [0-9]*; the stand-ins of the keyboard were asked setFrame: 10 times and layoutSubviews 9 times$' "$work/out"

# the program without the classes of the keyboard's views: nothing wrapped, nothing read, ended well
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/noprobe" >"$work/out2" 2>"$work/err2" || status=$?
test "$status" = 0
test "$(grep -F -x -c -- 'probless: no class of the keyboard'"'"'s views is in this process; the program ends' "$work/out2")" = 1
has2() { grep -F -x -- "$1" "$work/err2" >/dev/null || missing "err2" "$1"; }
has2 'Pong Sample: v263: keys: in noprobe: 0 of 4 methods of the keyboard'"'"'s views are wrapped (the views are read 250 ms after UIKit'"'"'s own work: their frame, their bounds and the views below; nothing is asked of UIKit otherwise; at most 10 reports)'
has2 'Pong Sample: v263: keys: in noprobe: 0 of 11 methods of the keyboard are wrapped (read after UIKit'"'"'s own work: the traits of the screen, the size of the keyboard with its width raised to the screen'"'"'s, the keyplanes asked for, the input mode, the frames of the views, the keyplane changes, the keys hit, the next input mode the globe takes)'
test "$(grep -c 'keys: report\|read for the first time\|abort: ' "$work/err2" || true)" = 0
test "$(grep -vc '^Pong Sample: v263: ' "$work/err2")" = 0

# a program that ends by an exception nothing catches, whose reason is in Chinese: the exception's name, its reason
# (every byte outside the lower code page as \xHH, for the kernel's channel takes none other) and call stack are said,
# then the
# frames of the abort; the death is still SIGABRT
# through another shell, whose report of the death (with the number of the program) is dropped: its exit status says the signal
status=$(sh -c 'DYLD_INSERT_LIBRARIES="$1" "$2" > "$3" 2> "$4"; echo $?' _ "$work/libpong-sample.dylib" \
    "$work/crash-exception" "$work/out3" "$work/err3" 2>/dev/null)
test "$status" = 134
grep -q '^Pong Sample: v263: abort: an exception was not caught: PongTestException: \\xe5\\x9c\\xa8\\xe5\\xa4\\x87\\xe5\\xbf\\x98\\xe5\\xbd\\x95\\xe9\\x87\\x8c\\xe5\\xbd\\x92\\xe6\\xa1\\xa3\\xe8\\xbf\\x99\\xe4\\xb8\\xaa\\xe5\\xaf\\xb9\\xe8\\xb1\\xa1; its call stack, innermost first: .*crash-exception+0x[0-9a-f]*' "$work/err3"
grep -q '^Pong Sample: v263: abort: signal 6; the frames of this thread, innermost first: libsystem_kernel\.dylib+0x[0-9a-f]* .*crash-exception+0x[0-9a-f]*' "$work/err3"
test "$(grep -c '^Pong Sample: v263: abort: ' "$work/err3")" = 3
# v271: the error under the exception and the other entry of its userInfo, in the order of the keys, every letter
# outside the lower code page as an escape
grep -F -x -- 'Pong Sample: v263: abort: the exception'"'"'s userInfo: NSUnderlyingErrorKey = Error Domain=PongTestDomain Code=3851; description: the data could not be written because its format is incorrect; reason: a PongTest object was in the property list; NSDebugDescription: property list written with an object of class PongTest; pong-note = a note in Chinese: \xe5\xa4\x87\xe5\xbf\x98\xe5\xbd\x95' "$work/err3"
# the other lines are Foundation's own report of the exception (it goes on after the library's handler)
test "$(grep -v '^Pong Sample: v263: ' "$work/err3" | grep -vc -E '^(\*\*\* |[[:space:]]*[0-9]+[[:space:]]|[[:space:]]*[()][[:space:]]*$|libc\+\+abi)')" = 0

# a program that ends by a call of abort: the frames of the thread are said; the death is still SIGABRT
# through another shell, whose report of the death (with the number of the program) is dropped: its exit status says the signal
status=$(sh -c 'DYLD_INSERT_LIBRARIES="$1" "$2" > "$3" 2> "$4"; echo $?' _ "$work/libpong-sample.dylib" \
    "$work/crash-abort" "$work/out4" "$work/err4" 2>/dev/null)
test "$status" = 134
grep -q '^Pong Sample: v263: abort: signal 6; the frames of this thread, innermost first: libsystem_kernel\.dylib+0x[0-9a-f]* libsystem_pthread\.dylib+0x[0-9a-f]* libsystem_c\.dylib+0x[0-9a-f]* crash-abort+0x[0-9a-f]* crash-abort+0x[0-9a-f]*' "$work/err4"
test "$(grep -c '^Pong Sample: v263: abort: ' "$work/err4")" = 1

# v269: the switcher of the globe in a program of its own (the library wraps its method there: the stand-ins are the
# controller of the input modes with the lists of v268, the switcher whose list lacks the Chinese keyboard, the modes)
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/switcher" >"$work/out5" 2>"$work/err5" || status=$?
test "$status" = 0
has5() { grep -F -x -- "$1" "$work/out5" >/dev/null || missing "out5" "$1"; }
has5 '1 the list lacks the Chinese keyboard (added, asked again): the globe takes zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US; the switcher'"'"'s list holds en_US@sw=QWERTY;hw=Automatic | emoji@sw=Emoji | zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
has5 '2 the list is whole now (UIKit'"'"'s first answer stands): the globe takes zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US; the switcher'"'"'s list holds en_US@sw=QWERTY;hw=Automatic | emoji@sw=Emoji | zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
has5 '3 the other direction (the list is not touched): the globe takes (nothing); the switcher'"'"'s list holds en_US@sw=QWERTY;hw=Automatic | emoji@sw=Emoji | zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
has5 '4 a selectable keyboard the controller has no mode for (not added): the globe takes emoji@sw=Emoji; the switcher'"'"'s list holds en_US@sw=QWERTY;hw=Automatic | emoji@sw=Emoji'
has5 '5 only the emoji keyboard is missing (not added): the globe takes zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US; the switcher'"'"'s list holds en_US@sw=QWERTY;hw=Automatic | zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
test "$(wc -l < "$work/out5" | tr -d ' ')" = 12
sed -E 's/ at t=[0-9]+ms//' "$work/err5" >"$work/fixed5"
has_fixed5() { grep -F -- "$1" "$work/fixed5" >/dev/null || missing "fixed5" "$1"; }
test "$(grep -c 'Pong Sample: v263: switcher: the globe asks for the next keyboard' "$work/fixed5")" = 6
has_fixed5 'Pong Sample: v263: switcher: in switcher: 1 of 1 methods of the globe'"'"'s switcher are wrapped (the next keyboard is asked of UIKit first; a keyboard that is enabled and selectable and missing from the switcher'"'"'s list is added to it; look 1)'
has_fixed5 'Pong Sample: v263: switcher: a special key'"'"'s touch-up is handed on by the star (1; a long press 0)'
has5 '6 the globe key'"'"'s touch-up is handed on by the star: 101 (a tap and a long press)'
# v274: the switcher'"'"'s list is loaded again with one keyboard (as on the phone of v269 and v273): the library makes it whole from the
# selectable keyboards, so that the globe takes the next keyboard and not the emoji path (-[UIInputSwitcher
# handleSwitchingKeyEvent:] takes that path unless the list holds two or more)
has5 '7 the switcher'"'"'s list is loaded again with one keyboard: it holds zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic'
has5 '8 the globe takes zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US from it; the switcher'"'"'s list holds zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic'
has5 '9 with one keyboard selectable the list holds en_US@sw=QWERTY;hw=Automatic'
# the HUD'"'"'s switcher keeps no list of its own: its view does, in a mutable array; the library adds what the view lacks
has5 '10 the switcher of the HUD is loaded with one keyboard: it holds en_US@sw=QWERTY;hw=Automatic, zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
has5 '11 the globe takes zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US from the switcher of the HUD; its list holds en_US@sw=QWERTY;hw=Automatic, zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
# the lines have a budget (24); the making whole has none
has5 '12 thirty more loads, each begun with one keyboard: 30 of 30 ended with two'
has_fixed5 'Pong Sample: v263: switcher: the globe asks for the next keyboard (1; the switcher is of class UIInputSwitcher): its list holds en_US@sw=QWERTY;hw=Automatic, emoji@sw=Emoji; selectable: zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic, emoji@sw=Emoji; the controller holds en_US@sw=QWERTY;hw=Automatic; next to use zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US; missing and added: zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US (PongTestMode; a hardware layout: __NSCFConstantString); UIKit'"'"'s first answer was emoji@sw=Emoji; the answer that stands is zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
has_fixed5 'missing and not added: (none); UIKit'"'"'s first answer was zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US; the answer that stands is zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
# v274: what the library says of the lists it makes whole (the first line once, then at most 24 of them: the budget is for the
# lines, not for the making whole, which the thirty loads of line 12 show)
has_fixed5 'Pong Sample: v263: switcher: the list of the switcher'"'"'s keyboards is made whole after it is loaded again (reloadInputModes of UIInlineInputSwitcher: 1; of UIInputSwitcherView, the list of the HUD'"'"'s switcher: 1)'
has_fixed5 'Pong Sample: v263: switcher: the switcher'"'"'s list of keyboards held en_US@sw=QWERTY;hw=Automatic (1): it is made from the selectable keyboards (2 in it now, in a switcher of class UIInlineInputSwitcher): zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US, en_US@sw=QWERTY;hw=Automatic'
has_fixed5 'Pong Sample: v263: switcher: the switcher'"'"'s list of keyboards holds en_US@sw=QWERTY;hw=Automatic (1, in a switcher of class UIInlineInputSwitcher): and the controller offers fewer than two keyboards that are not the emoji keyboard'
has_fixed5 'Pong Sample: v263: switcher: the switcher'"'"'s list of keyboards held en_US@sw=QWERTY;hw=Automatic (1): it is made from the selectable keyboards (2 in it now, in a switcher of class UIInputSwitcherView): en_US@sw=QWERTY;hw=Automatic, zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
test "$(grep -c 'switcher: the switcher'"'"'s list of keyboards' "$work/fixed5")" = 24
test "$(grep -c 'in a switcher of class UIInputSwitcherView' "$work/fixed5")" = 1
has_fixed5 'missing and not added: zz_ZZ-Ghost@sw=Ghost (the controller has no mode for it; a hardware layout: none); UIKit'"'"'s first answer was emoji@sw=Emoji; the answer that stands is emoji@sw=Emoji'
has_fixed5 'missing and not added: emoji@sw=Emoji (PongTestMode; a hardware layout: none); UIKit'"'"'s first answer was zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US; the answer that stands is zh_Hans-Pinyin@sw=Pinyin-Simplified;hw=US'
echo "== switcher: exit status 0; the globe takes the Chinese keyboard when the switcher's list lacks it (added, asked again), UIKit's first answer stands when the list is whole, the other direction is not touched, a keyboard without a mode and the emoji keyboard are not added; the star hands on the touch-up of every special key (v274: the line said it was the globe key's); (v274) a list loaded again with one keyboard is made whole from the selectable keyboards, for the inline switcher and for the view of the HUD's switcher, the globe takes the next keyboard from both, and the lines have a budget while the making whole has none; with one keyboard selectable the list is left as UIKit made it"
# v270: the live wallpaper's display link: the library holds its frame rate range at 10 a second (the program is
# called as the extension of the phone; the stand-in of the display link has another name on this Mac)
status=0
DYLD_INSERT_LIBRARIES="$work/libpong-sample.dylib" "$work/MercuryPosterExtension" >"$work/out6" 2>"$work/err6" || status=$?
test "$status" = 0
has6() { grep -F -x -- "$1" "$work/out6" >/dev/null || missing "out6" "$1"; }
has6 '1 the lock screen'"'"'s live wallpaper: asked (60, 120, 120); the link now holds (10, 10, 10)'
has6 '2 a range already low: asked (5, 8, 8); the link now holds (5, 8, 8)'
has6 '3 a wide range: asked (2, 60, 30); the link now holds (2, 10, 10)'
has6 '4 three seconds after the last touch: the link holds (2, 2, 2)'
has6 '5 a wide range asked while the wallpaper rests: asked (2, 60, 30); the link now holds (2, 2, 2)'
has6 '6 three seconds after a touch: the link holds (10, 10, 10)'
has6 '7 unlock animation: asked (80, 120, 120); the link now holds (30, 30, 30)'
has6 '7b writer over budget: the link holds (30, 30, 30)'
has6 '9 unlock while writer over budget: asked (80, 120, 120); the link now holds (15, 15, 15)'
has6 '8 after the unlock animation: the link holds (10, 10, 10)'
test "$(wc -l < "$work/out6" | tr -d ' ')" = 10
sed -E 's/ at t=[0-9]+ms//' "$work/err6" >"$work/fixed6"
has_fixed6() { grep -F -- "$1" "$work/fixed6" >/dev/null || missing "fixed6" "$1"; }
has_fixed6 'Pong Sample: v263: wallpaper: in MercuryPosterExtension: 1 of 1 methods of the display link are wrapped (the live wallpaper'"'"'s frame rate is held at 10 a second)'
has_fixed6 'Pong Sample: v263: wallpaper: the live wallpaper'"'"'s frame rate range (minimum 60, maximum 120, preferred 120) is made (10, 10, 10)'
has_fixed6 'Pong Sample: v263: wallpaper: the live wallpaper'"'"'s frame rate range (minimum 2, maximum 60, preferred 30) is made (2, 10, 10)'
# v275: nobody touches the phone for four seconds: the link rests at two frames a second, a range asked then is held at two
# as well, and a touch brings ten back (the thread of the library asks once a second)
has_fixed6 'Pong Sample: v263: wallpaper: a thread of this process lets the live wallpaper rest at 2 a second after 3 s without a touch'
has_fixed6 'Pong Sample: v263: wallpaper: nobody has touched the phone (4000 ms since the last touch): the live wallpaper'"'"'s frame rate range is made (2, 2, 2)'
has_fixed6 'Pong Sample: v263: wallpaper: the live wallpaper'"'"'s frame rate range (minimum 2, maximum 60, preferred 30) is made (2, 2, 2)'
has_fixed6 'Pong Sample: v263: wallpaper: a touch came (0 ms since the last touch): the live wallpaper'"'"'s frame rate range is made (10, 10, 10)'
has_fixed6 'wallpaper v287: fixed unlock ceiling=30 Hz for up to 600 ms'
has_fixed6 'wallpaper v287: fixed unlock ceiling=15 Hz for up to 600 ms'
test "$(grep -c 'frame rate range is made (' "$work/fixed6")" = 3
test "$(grep -c 'is made (' "$work/fixed6")" = 9
test "$(grep -c 'wallpaper:' "$work/fixed6")" = 11
echo "== wallpaper: exit status 0; the live wallpaper's display link is held at 10 frames a second (60 to 120 asked: 10 given; a range already low stays; a wide range keeps its minimum and takes 10); (v275) it rests at 2 after three seconds without a touch, a range asked then is held at 2, a touch brings 10 back"

# v270: the look again: the star is wrapped when the library is loaded (it says so); the class of the switcher is made
# two seconds in, and the library looks again once a second in its first seconds; the star is not wrapped twice
status=0
wait "$late_pid" || status=$?
test "$status" = 0
has7() { grep -F -x -- "$1" "$work/out7" >/dev/null || missing "out7" "$1"; }
has7 '1 the star handed on 2 touch-ups (one before the switcher'"'"'s class was there, one after it came)'
has7 '2 the switcher made at run time answers emoji@sw=Emoji before the look again and emoji@sw=Emoji after it'
test "$(wc -l < "$work/out7" | tr -d ' ')" = 2
sed -E 's/ at t=[0-9]+ms//' "$work/err7" >"$work/fixed7"
has_fixed7() { grep -F -- "$1" "$work/fixed7" >/dev/null || missing "fixed7" "$1"; }
has_fixed7 'Pong Sample: v263: switcher: in late: 0 of 1 methods of the globe'"'"'s switcher are wrapped (the next keyboard is asked of UIKit first; a keyboard that is enabled and selectable and missing from the switcher'"'"'s list is added to it; look 1)'
has_fixed7 'Pong Sample: v263: switcher: a special key'"'"'s touch-up is handed on by the star (1; a long press 0)'
has_fixed7 'Pong Sample: v263: switcher: a special key'"'"'s touch-up is handed on by the star (2; a long press 0)'
grep -q -F 'Pong Sample: v263: switcher: in again: 1 of 1 methods of the globe'"'"'s switcher are wrapped (' "$work/fixed7" || { echo "host test of the library of v263: the check that failed: the look again did not wrap the switcher made at run time" >&2; exit 1; }
test "$(grep -c "touch-up is handed on by the star" "$work/fixed7")" = 2
# v273: the cost of a call into the kernel, measured once in this process at the twelfth tick, names the process: the
# look again, asked with "again", must not have written that over its name (until v272 the line said "in again")
grep -q '^Pong Sample: v263: cost of a call in late (wall us and processor us for one call): getpid [0-9.]*/[0-9.]*; sysctlbyname [0-9.]*/[0-9.]*; ' "$work/fixed7" || { echo "host test of the library of v263: the check that failed: the cost of a call is not said in the name of the program late after a look again (the line is: $(grep '^Pong Sample: v263: cost of a call' "$work/fixed7"))" >&2; exit 1; }
test "$(grep -c 'cost of a call in again' "$work/fixed7")" = 0
test "$(grep -c 'cost of a call' "$work/fixed7")" = 1
echo "== late: exit status 0; the star handed on two touch-ups (wrapped once), the switcher made at run time is wrapped by a look again, and the cost of a call into the kernel is said in the name of the process after it"

# v273: hostile.m, four modes.  Until v272 the library sorted the keys of a userInfo by compare:, read as an error
# anything that answered domain and code (and its domain as a string), asked the userInfo for allKeys as if it were a
# dictionary, and sent name and reason to whatever was thrown; and it wrote a fourth line after three.  Each mode ends by
# SIGABRT with no line of another kind and no line too long for the channel.
hostile() {
  hostile_status=$(sh -c 'DYLD_INSERT_LIBRARIES="$1" "$2" "$3" > "$4" 2> "$5"; echo $?' _ "$work/libpong-sample.dylib" \
      "$work/hostile" "$1" "$work/out8" "$work/err8" 2>/dev/null)
  if [ "$hostile_status" != 134 ] || [ "$(awk '{ if (length($0) > 1000) bad++ } END { print bad + 0 }' "$work/err8")" != 0 ] || \
     [ "$(grep -v '^Pong Sample: v263: ' "$work/err8" | grep -vc -E '^(\*\*\* |[[:space:]]*[0-9]+[[:space:]]|[[:space:]]*[()][[:space:]]*$|libc\+\+abi)')" != 0 ]; then
    echo "host test of the library of v263: the check that failed: the hostile mode $1 did not end by SIGABRT with no line of another kind and none too long" >&2
    return 1
  fi
}
count8() { grep -F -x -c -- "$1" "$2" || true; }      # the line, the file
hostile keys
test "$(grep -c '^Pong Sample: v263: abort: ' "$work/err8")" = 3
# the exception is named with Chinese letters: in its name too, every byte outside the lower code page is an escape
grep -q '^Pong Sample: v263: abort: an exception was not caught: Pong\\xe5\\xa4\\x87\\xe5\\xbf\\x98\\xe5\\xbd\\x95Exception: hostile; its call stack, innermost first: CoreFoundation+0x[0-9a-f]* libobjc\.A\.dylib+0x[0-9a-f]* hostile+0x[0-9a-f]* ' "$work/err8" || { echo "host test of the library of v263: the check that failed: the name of an exception with Chinese letters is not written as escapes" >&2; exit 1; }
# the keys in the order of their letters, by this library itself: the one that compares not has its place; the false
# error says its description (it is no NSError, though it answers domain and code); NSNull, a number and a Chinese
# string say what they are; a key without letters comes last, by its class; the error under the error whose own
# userInfo holds things that are not errors
sed -E 's/description: [^;]*\(PongOuter error 5\.\);/description: (the description Foundation gives an error of no userInfo);/' "$work/err8" >"$work/fixed8"
test "$(count8 'Pong Sample: v263: abort: the exception'"'"'s userInfo: NSUnderlyingErrorKey = Error Domain=PongOuter Code=5; description: (the description Foundation gives an error of no userInfo); pong-fake = a fake error; pong-note = a note in Chinese: \xe5\xa4\x87\xe5\xbf\x98\xe5\xbd\x95; pong-null = <null>; pong-number = 3851; pong.key.1 = the value of a key that compares not; pong.under = Error Domain=PongUnder Code=91; description: outer description; reason: outer reason; NSDebugDescription: the debug text; <PongMuteKey> = the value of a key without letters' "$work/fixed8")" = 1
# sixteen entries of 143 letters (a value of 140): three lines (five entries each) and the last counts the one not written;
# and the x's of every value whole (122 after "entry": none cut by the end of a line)
hostile long
test "$(grep -c '^Pong Sample: v263: abort: ' "$work/err8")" = 5
test "$(grep -c '^Pong Sample: v263: abort: .*userInfo: pong-00 = 00 value of the entryx*; pong-01 = 01 value of the entryx*; pong-02 = 02 value of the entryx*; pong-03 = 03 value of the entryx*; pong-04 = 04 value of the entryx*$' "$work/err8")" = 1
test "$(grep -c '^Pong Sample: v263: abort:   pong-05 = 05 value of the entryx*; pong-06 = 06 value of the entryx*; pong-07 = 07 value of the entryx*; pong-08 = 08 value of the entryx*; pong-09 = 09 value of the entryx*$' "$work/err8")" = 1
test "$(grep -c '^Pong Sample: v263: abort:   pong-10 = 10 value of the entryx*; pong-11 = 11 value of the entryx*; pong-12 = 12 value of the entryx*; pong-13 = 13 value of the entryx*; pong-14 = 14 value of the entryx*; 1 more not written$' "$work/err8")" = 1
test "$(awk '{ n = split($0, t, /[ ;]/); for (i = 1; i <= n; i++) if (t[i] ~ /^entryx+$/) { if (length(t[i]) != 127) bad++; values++ } } END { print bad + 0, values + 0 }' "$work/err8")" = "0 15"
# a userInfo that is an array: no line for it; the thrown thing is said by its class and its description
hostile array
test "$(grep -c '^Pong Sample: v263: abort: ' "$work/err8")" = 2
sed -E 's/not caught: [A-Za-z_0-9]+: /not caught: <its class>: /' "$work/err8" >"$work/fixed8"
test "$(count8 'Pong Sample: v263: abort: an exception was not caught: <its class>: (\x0a    one\x0a); its call stack, innermost first:' "$work/fixed8")" = 1
# an object that is no exception is thrown, of a class with Chinese letters in its name: its class and its description,
# escaped; no call stack
hostile object
test "$(grep -c '^Pong Sample: v263: abort: ' "$work/err8")" = 2
test "$(count8 'Pong Sample: v263: abort: an exception was not caught: PongThrown\xe5\xa4\x87\xe5\xbf\x98\xe5\xbd\x95: an object that is not an exception; its call stack, innermost first:' "$work/err8")" = 1
echo "== hostile: four modes, each ended by SIGABRT; the keys of a userInfo in the order of their letters with a key that compares not and one without letters last; a name with Chinese letters is escaped; a false error says its description; NSNull, a number and a Chinese string are said; sixteen long entries take three lines and the last counts the one not written; a userInfo that is an array and an object that is no exception end without the library throwing"
# no line of the library is longer than the channel takes, and every line carries the prefix
for f in err err2 err4 err5 err6 err7; do
  test "$(awk '{ if (length($0) > 1000) bad++ } END { print bad + 0 }' "$work/$f")" = 0
  test "$(grep -vc '^Pong Sample: v263: ' "$work/$f")" = 0
done
grep '^Pong Sample: v263: ' "$work/err3" | awk '{ if (length($0) > 1000) bad++ } END { exit bad + 0 }'
echo "== hostsample: exit status 0; the burning thread was the busiest in at least eight seconds and had sixteen looks at chance instants in each of them, none a stop of a millisecond, with its user's and kernel's time told apart and its places named by each frame's place in its image and the stack of the first place; the library's own thread was never looked at; the cost of a call into the kernel was measured once, and the cost of a change of thread (a thread that only runs in user mode was stopped twenty times and found in user code in at least fifteen of them, with eight threads of the lowest priority running too; another thread was woken and answered; two milliseconds in user mode were counted as the user's time); the storm of pong.storm was reported; the keyboard's layout was read after UIKit's work in the application that shows it (the traits of the screen, the size for an input mode with its width raised to the screen's and the keyboard's default size, the keyplanes asked for, the input mode at the show, the views with those below the star and below its keyplane view, the key hit, the change of keyplane), the next input mode the globe takes was read from the controller of the input modes with its lists, the test of v263 was made on the sampler's own thread (a thread that ended between the listing and the watch kept no watch: with the program asking for the guard exceptions iOS delivers, no port the library had no right to was named), and the question to MobileGestalt once, with the answers of the test; the host views as the stand-ins place them, three times; a program without the classes had nothing wrapped; a program that ended by an exception whose reason is in Chinese said it byte by byte as escapes and one that ended by abort said its frames, and both still died of SIGABRT; after a look again the cost of a call is said in the name of the process; four hostile throws (a key that compares not, a false error, sixteen long entries, a userInfo that is an array, an object that is no exception) took no exception out of the library and still died of SIGABRT"
echo "host test of the library of v263 passed"
