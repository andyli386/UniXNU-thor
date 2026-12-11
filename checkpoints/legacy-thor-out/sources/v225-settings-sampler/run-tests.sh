#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p test-bin
cc=(xcrun --sdk macosx clang -arch arm64 -g -O1 -Wall -Wextra -Werror -fsanitize=address,undefined)
"${cc[@]}" sampler-test.c -o test-bin/sampler
"${cc[@]}" mach-test.c candidate/tap_pc225.c -o test-bin/mach
for a in window chain; do
  "${cc[@]}" -fobjc-arc -fblocks -framework Foundation "$a"-tests.m candidate/tap_pc225.c -o test-bin/"$a"
done
test-bin/sampler
test-bin/mach
test-bin/window
test-bin/chain
test-bin/chain legacy-first
