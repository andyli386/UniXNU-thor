#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
w=$(cd "$(dirname "$0")" && pwd -P)
o=$(dirname "$w")
r="$o/v227-unified"
cd "$o"
until test -f "$w/reviewed-build.status"; do sleep 2; done
test "$(cat "$w/reviewed-build.status")" = 0
for f in v227-dpu-work/cape-stage.status v227-dpu-work/cape-pp/compile.status v227-analysis/adsp/cross.status v227-turnip-pack-work/replay.status v227-intake/vk-audit/status; do test "$(cat "$f")" = 0; done
python3.13 -IB "$w/apply-approved.py" v227-dpu-work/thor-cape-pp0-observation.patch 05-cape-pp0-observation.patch 9284cdbcc578efc76532c608892380dee2e90a683bcc8a7304bb19713bd9e6e0 build-tree/.cache/xnu-work xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo 'Observe PP0 completion on the verified Thor Cape 8.5 INTF1 single-pingpong route.'
python3.13 -IB "$w/apply-approved.py" v227-analysis/adsp/0001-adsp-pristine-ap-handoff.patch 06-pristine-adsp-ap-handoff.patch 2c9bfd3389b28c84f647bb433ef0fa51f528c2a022d679c2bf26fc88e137786f device pong-power/QcomSmem.o 'Accept only pristine, uncached AP-owned entries in a cold ADSP SMEM handoff, retaining peer ownership rejection and reporting the exact blocker.' --token 'THOR ADSP EDGE V227: present=' --object-sha c05a7f29a993f822cf7c97b1d8ac7db4db8b5b8b560a021e4bb42b9dda018782
python3.13 -IB "$w/freeze-components.py"
python3.13 -IB v227-turnip-pack-work/include-approved.py
bash "$r/prepare/build.sh"
python3.13 -IB "$w/check-display-objects.py" candidate >"$r/prepare/evidence/independent-candidate-display.json"
python3.13 -IB "$w/check-rebuilt.py"
python3.13 -IB "$w/record-evidence.py"
python3.13 -IB "$r/prepare/audit-driver-objects.py" >"$r/prepare/compiled-object-audit.json"
python3.13 -IB "$r/prepare/record-source.py"
python3.13 -IB "$w/provisional.py" >"$w/components-verification.json"
