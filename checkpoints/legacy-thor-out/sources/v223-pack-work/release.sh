#!/bin/bash
set -uo pipefail
cd "$(dirname "$0")/.."
p=v223-unified/prepare
w=v223-pack-work
(
  set -e
  test "$(cat "$w/metal-stage.status")" = 0
  test "$(cat "$w/final-settings-stage.status")" = 0
  test "$(cat v223-navcpu-fallback/test.status)" = 0
  test "$(cat v223-render-work/archive.status)" = 0
  bash "$p/build.sh"
  python3.13 -IB "$w/record-evidence.py"
  bash "$p/package.sh"
  cmp "$p/unified-package.json" v223-unified/unified-verification.json
  python3.13 -IB - <<'PY'
import hashlib,json
from pathlib import Path
r=Path('v223-unified');s=json.loads((r/'unified-verification.json').read_bytes())
with (r/s['image']).open('rb') as f:assert s['image_sha256']==hashlib.file_digest(f,'sha256').hexdigest()
assert s['source_lock_sha256']==hashlib.sha256((r/'prepare/source-lock.json').read_bytes()).hexdigest()
print('verified image',s['image'],s['image_sha256'],s['image_bytes'],s['kernel_uuid'],s['source_lock_sha256'])
PY
) >"$p/final-release.log" 2>&1
rc=$?
echo "$rc" >"$p/final-release.status"
echo "$rc" >"$p/package.status"
exit "$rc"
