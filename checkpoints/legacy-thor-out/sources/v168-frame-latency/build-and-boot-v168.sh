#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
test ! -e "$out/temporary-boot-v168.log"
test -s "$out/v168-patches/integrated-sources.json"
/bin/bash "$out/run-v168.sh"
test -f "$out/pack.ready"
test -f "$out/kernel/verified.ready"
test -s "$out/boot-thor-unixnu-v168-frame-latency.img"
stat -f '%z bytes %N' "$out/boot-thor-unixnu-v168-frame-latency.img"
/bin/bash "$out/temporary-boot-v168.sh"
date '+%Y-%m-%d %H:%M:%S %z' > "$out/temporary-boot.accepted"
