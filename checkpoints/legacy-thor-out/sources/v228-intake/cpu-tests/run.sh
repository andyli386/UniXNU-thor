#!/bin/bash
# usage: run.sh <header> <label> [policy]   (env TRACE=1 / LOGS=1 for details)
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp "$here"/{mock.h,test.cc} "$tmp"/; cp -R "$here"/{IOKit,kern,pexpert} "$tmp"/; cp "$1" "$tmp"/PongCpuPolicy.h
clang++ -std=c++17 -stdlib=libc++ -g -O1 -fsanitize=address,undefined -Wno-everything -I"$tmp" "$tmp"/test.cc -o "$tmp"/t 2>"$tmp"/cc.log || { cat "$tmp"/cc.log; exit 2; }
status=0
for s in 1 2 3 4 5 6 7; do
  out=$("$tmp"/t "$s" "${3:--1}" 2>&1); rc=$?
  names=("" "latched status, saturated clusters" "quarter-core UI thread" "UI work outlasting the window" "heavy load, no touch" "idle" "hardware below request" "other board (no Thor default)")
  printf '[%s] %s\n' "$s" "${names[$((s+0))]}"
  echo "$out" | grep -E "FAIL|ok  |first seen|last seen|from .* to |top row|FAILURES|ALL PASS|Assertion|runtime error" | sed "s/^/  /"
  [ $rc -ne 0 ] && { status=1; echo "$out" | grep -E "Assertion|runtime error|ERROR" | head -5; }
done
echo "== $2: $([ $status -eq 0 ] && echo ALL SCENARIOS PASS || echo FAILURES)"
exit $status
