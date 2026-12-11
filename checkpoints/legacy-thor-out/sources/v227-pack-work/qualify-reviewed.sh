#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
w=$(cd "$(dirname "$0")" && pwd -P)
o=$(dirname "$w")
r="$o/v227-unified"
cd "$o"
until test -f "$w/fallback-build.status"; do sleep 2; done
test "$(cat "$w/fallback-build.status")" = 0
for f in v227-input-work/{compile,test}.status v227-dpu-work/{compile,test-raster}.status v227-metal-work/{sealed,planes,reuse}.status; do test "$(cat "$f")" = 0; done
python3.13 -IB "$w/apply-approved.py" v227-dpu-work/thor-base-raster-receipt.patch 03-native-raster-outcome.patch 95bd115356e71987168426a77fcdcadc46f3f6e9b78dd5b0df165c96f3072f7d build-tree/.cache/xnu-work xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo 'Distinguish base-layer raster completion from rejected draws in the native CPU writeback counters.' --token 'written=%llu raster=%llu skipped=%llu'
python3.13 -IB "$w/apply-approved.py" v227-input-work/cpu-limit-receipt.patch 04-read-epss-limits.patch a9d0d01cde3686454b42a58ca0dd9238eba44253ad057cec61af712a644470a0 . armcpu/ArmCpu.o 'Report available CPU frequency limits in bounded existing input samples without changing governor policy.' --token 'THOR CPU LIMIT V227: touch_us=' --object-sha 0b3f3cb36d525ce314651366831091c81a55c3bad889a71e358e689190cc85f0
python3.13 -IB "$w/freeze-reviewed.py"
bash "$r/prepare/build.sh"
python3.13 -IB "$w/check-display-objects.py" base >"$r/prepare/evidence/independent-parent-display.json"
python3.13 -IB "$w/check-display-objects.py" candidate >"$r/prepare/evidence/independent-candidate-display.json"
python3.13 -IB "$w/check-rebuilt.py"
python3.13 -IB "$w/record-evidence.py"
python3.13 -IB "$r/prepare/audit-driver-objects.py" >"$r/prepare/compiled-object-audit.json"
python3.13 -IB "$r/prepare/record-source.py"
python3.13 -IB "$w/provisional.py" >"$w/reviewed-verification.json"
