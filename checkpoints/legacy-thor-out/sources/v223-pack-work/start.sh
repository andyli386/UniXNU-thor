#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
w=v223-pack-work
p=v223-unified/prepare
for i in {1..180}; do
    if [ -f "$w/clone.status" ] && [ -f "$w/parent-verify.status" ]; then break; fi
    sleep 1
done
test "$(cat "$w/clone.status")" = 0
test "$(cat "$w/parent-verify.status")" = 0
cmp "$p/evidence/v222-reverified.json" v222-unified/unified-verification.json
shasum -a 256 "$w/collector.patch"
sha=$(shasum -a 256 "$w/collector.patch" | cut -d' ' -f1)
python3.13 -IB "$w/apply-approved.py" "$w/collector.patch" 01-collector-directory.patch "$sha" . xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/kern_exec.o "Stage the signed diagnostic payload under a release-specific path and corroborate the same v223 boot in both console histories." --token /private/var/thor-console-v223/libpong-console-v205.dylib
python3.13 -IB v223-history-work/check.py >v223-history-work/check.log
python3.13 -IB "$w/prepare-host.py" >"$p/evidence/mixed-boot-reader.log"
python3.13 -IB "$p/stage-path.py" stage >"$w/stage.log"
bash "$p/build.sh"
