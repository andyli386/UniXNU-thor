#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
support=(base/ArmSmmu4K.c base/ArmSmmu4KContext.c base/ArmSmmu4KProgram.c base/ArmSmmu4KStreams.c base/ArmSmmu4KAudit.c base/ArmSmmu4KMmio.c base/ArmSmmu4KTableMemory.c tests/permission-ref.c)
test "$(uname -m)" = arm64
for n in base candidate; do
  for testname in test_live concurrent matched; do
    clang -std=c11 -O1 -g -fsanitize=address,undefined -I"$n" "$n"/ArmSmmu4KLive.c "${support[@]}" tests/"$testname".c -o build/"$testname-$n"
    build/"$testname-$n" > build/"$testname-$n".log
  done
done
clang -O2 -Ibase -c base/ArmSmmu4KLive.c -o build/base.o
clang -O2 -Icandidate $(cat build/names) -c candidate/ArmSmmu4KLive.c -o build/candidate.o
clang -O2 -Ibase tests/paired.c build/base.o build/candidate.o "${support[@]}" -o build/paired
build/paired > build/paired.log
