#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
w=$(cd "$(dirname "$0")" && pwd -P)
o=$(dirname "$w")
r="$o/v227-unified"
cd "$o"
test "$(cat "$w/observer-build.status")" = 0
test "$(cat v227-display-work/tables.status)" = 0
test "$(cat v227-display-work/compile-tables.status)" = 0
test ! -f "$r/prepare/release.ok"
python3.13 -IB "$w/apply-approved.py" v227-display-work/002-batch-contiguous-table-visibility.patch 07-batch-table-visibility.patch "${1:?need confirmed SHA}" device pong-adreno/ArmSmmu4KLive.o 'Publish contiguous modified GPU leaf table pages together within 64 KiB while retaining full descriptor validation, TLB invalidation and poisoned failure state.'
python3.13 -IB "$w/include-table-edits.py"
bash "$r/prepare/build.sh"
python3.13 -IB "$w/record-evidence.py"
python3.13 -IB "$r/prepare/audit-driver-objects.py" >"$r/prepare/compiled-object-audit.json"
python3.13 -IB "$r/prepare/record-source.py"
python3.13 -IB "$w/provisional.py" >"$w/tables-verification.json"
