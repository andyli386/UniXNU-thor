#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
test ! -e "$out/temporary-boot-v169.log"
test -s "$out/v169-patches/integrated-sources.json"
/bin/bash "$out/run-v169.sh"
test -f "$out/pack.ready"
test -f "$out/kernel/verified.ready"
test -s "$out/boot-thor-unixnu-v169-freeze-recovery.img"
stat -f '%z bytes %N' "$out/boot-thor-unixnu-v169-freeze-recovery.img"
/bin/bash "$out/temporary-boot-v169.sh"
date '+%Y-%m-%d %H:%M:%S %z' > "$out/temporary-boot.accepted"
