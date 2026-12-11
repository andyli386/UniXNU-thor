#!/bin/bash
set -uo pipefail
cd "$(dirname "$0")/.."
p=v224-unified/prepare
w=v224-pack-work
(
    set -e
    python3.13 -IB - <<'PY'
from pathlib import Path
import json
r=Path('v224-unified/prepare')
s=json.loads((r/'scope.json').read_bytes()); assert len(s['changes'])>1
assert all((r/p['file']).exists() for p in s['patches'])
PY
    test "$(cat "$w/final-scope.status")" = 0
    for f in v224-direct-work/test.status v224-settings-work/test-cpu.status v224-display-work/test-reclaim.status v224-wifi-work/build/tests.status v224-radio-work/build/verify.status; do
        test "$(cat "$f")" = 0
    done
    test "$(cat "$p/build.status")" = 0
    python3.13 -IB "$w/record-evidence.py"
    bash "$p/package.sh"
    cmp "$p/unified-package.json" v224-unified/unified-verification.json
    python3.13 -IB - <<'PY'
from pathlib import Path
import hashlib,json
r=Path('v224-unified');cfg=json.loads((r/'unified-verification.json').read_bytes())
def hashfile(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
assert hashfile(r/cfg['image'])==cfg['image_sha256']
assert hashfile(r/'prepare/source-lock.json')==cfg['source_lock_sha256']
print(cfg['image'],cfg['image_sha256'],cfg['image_bytes'], cfg['kernel_uuid'],cfg['source_lock_sha256'])
PY
) >"$p/final-release.log" 2>&1
rc=$?
echo "$rc" >"$p/final-release.status";echo "$rc" >"$p/package.status"
exit "$rc"
