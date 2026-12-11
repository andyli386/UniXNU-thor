#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p test-bin test-data
td=$(mktemp -d "$PWD/test-data/trial.XXXXXX")
echo "$td" >test-data/latest
cc=(xcrun --sdk macosx clang -arch arm64 -Wall -Wextra -Werror -O1 -g -fblocks -fsanitize=address,undefined)
"${cc[@]}" -fobjc-arc -framework Foundation "-DTHOR_RETURN_DIR=\"$td\"" return-host.m -o test-bin/return
for t in window-tests chain-tests integration-test edge-test;do
 src=(candidate/return225.c)
 if [[ "$t" != "integration-test" ]]; then src+=(candidate/tap_pc225.c);fi
 "${cc[@]}" -fobjc-arc -framework Foundation "-DTHOR_RETURN_DIR=\"$td\"" "$t".m "${src[@]}" -o test-bin/"$t"
 test-bin/"$t"
done
test-bin/chain-tests legacy-first
"${cc[@]}" -Itest-sdk -fobjc-arc -framework Foundation nav-test.m candidate/navigation_completion185.m -o test-bin/nav
test-bin/nav
"${cc[@]}" sampler-test.c -o test-bin/sampler
test-bin/sampler
"${cc[@]}" mach-test.c candidate/tap_pc225.c -o test-bin/mach
test-bin/mach
test-bin/return
