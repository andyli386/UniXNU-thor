#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
test ! -e "$out/temporary-boot-v176.log"
test -s "$out/v170-patches/integrated-sources.json"
/bin/bash "$out/run-v176.sh"
test -f "$out/pack.ready"
test -f "$out/kernel/verified.ready"
test -s "$out/boot-thor-unixnu-v176-switcher-guard.img"
stat -f '%z bytes %N' "$out/boot-thor-unixnu-v176-switcher-guard.img"
/bin/bash "$out/temporary-boot-v176.sh"
date '+%Y-%m-%d %H:%M:%S %z' > "$out/temporary-boot.accepted"
