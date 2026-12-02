#!/bin/bash
# Host harness of the kernel's storm rules (bsd/kern/thor_storm.h): the rule of v251 and the slow loop of v274.  The header is
# the one of a kernel's working copy (the code the phone runs there): it is copied at every run next to the test, compiled
# with stand-ins of the kernel's headers (stub/) and with the address and undefined-behaviour sanitizers.
# usage: run.sh [<kernel's working copy>]      (default: work/v274-unified of the thor root; its xnu-work holds the header)
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
thor=${THOR_ROOT:-$(cd "$here/../../../.." && pwd)}
work=${1:-$thor/work/v274-unified}
header=$work/build-tree/.cache/xnu-work/bsd/kern/thor_storm.h
[ -f "$header" ] || { echo "no header at $header (give the kernel's working copy)"; exit 2; }
grep -q 'thor_storm_quick' "$header" || { echo "the header at $header has no slow loop of v274"; exit 2; }
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp "$header" "$tmp/thor_storm.h" || exit 2
echo "$(shasum -a 256 "$header" | cut -c1-64)  $(basename "$work")/bsd/kern/thor_storm.h"
clang -std=gnu17 -D_DARWIN_C_SOURCE -g -O1 -fsanitize=address,undefined -Wall -Wno-deprecated-declarations -Wno-gnu-logical-op \
    -I"$tmp" -I"$here/stub" "$here/test.c" -o "$tmp/storm" 2>"$tmp/cc.log"
rc=$?
if [ $rc -ne 0 ]; then grep -E "error|warning" "$tmp/cc.log" | head -30; exit 2; fi
"$tmp/storm"
rc=$?
exit $rc
