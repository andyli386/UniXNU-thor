#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
test ! -e "$out/temporary-boot-v171.log"
test -s "$out/v170-patches/integrated-sources.json"
/bin/bash "$out/run-v171.sh"
test -f "$out/pack.ready"
test -f "$out/kernel/verified.ready"
test -s "$out/boot-thor-unixnu-v171-freeze-diagnostics.img"
stat -f '%z bytes %N' "$out/boot-thor-unixnu-v171-freeze-diagnostics.img"
/bin/bash "$out/temporary-boot-v171.sh"
date '+%Y-%m-%d %H:%M:%S %z' > "$out/temporary-boot.accepted"
