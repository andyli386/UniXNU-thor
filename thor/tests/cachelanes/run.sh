#!/bin/bash
# Host test of submit/NativeAdrenoCacheLanes.h of the GPU driver (drivers/PongAdreno): the algorithm of the lanes of a
# submit's cache maintenance over std::mutex, a condition_variable and threads in place of the IOLock and the thread calls.
# Three builds: plain, under the thread sanitiser, under the address and undefined-behaviour sanitisers.
# usage: run.sh [<device repository>]      (default: three levels up)
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=${1:-$(cd "$here/../../.." && pwd)}
header=$repo/drivers/PongAdreno/submit/NativeAdrenoCacheLanes.h
[ -f "$header" ] || { echo "the lanes header is not in $repo/drivers/PongAdreno/submit" >&2; exit 2; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
status=0
for flags in "-O2" "-O1 -g -fsanitize=thread" "-O1 -g -fsanitize=address,undefined"; do
  xcrun clang++ -std=c++17 -Wall -Wextra -Werror $flags -DHEADER="\"$header\"" "$here/main.cpp" -o "$work/lanes" || exit 2
  echo "== built with $flags"
  "$work/lanes" || status=1
done
exit $status
