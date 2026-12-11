#!/bin/bash
set -uo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
p=v225-unified/prepare
w=v225-pack-work
(
    set -e
    test "$(cat "$p/build.status")" = 0
    test "$(cat "$w/host-journal.status")" = 0
    test "$(cat "$w/wifi-integrated.status")" = 0
    test "$(cat v225-reclaim-review/test.status)" = 0
    python3.13 -IB "$w/record-evidence.py"
    bash "$p/package.sh"
    cmp "$p/unified-package.json" v225-unified/unified-verification.json
    python3.13 -IB - <<'PY'
from pathlib import Path
import hashlib,json
r=Path('v225-unified');p=r/'prepare';v=json.loads((r/'unified-verification.json').read_bytes())
def sha(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()
assert v['image_sha256']==sha(r/v['image']) and v['kernel_sha256']==sha(r/'kernel/kernel-ipados18-thor.macho')
assert v['source_lock_sha256']==sha(p/'source-lock.json')
assert v['runtime']['libpong-settings-v185.dylib']['sha256'] == sha(p/'settings/libpong-settings-v185.dylib')
print(json.dumps({k:v[k] for k in ('image','image_bytes','image_sha256','kernel_uuid','kernel_sha256','source_lock_sha256','filesystem_check')},indent=2))
PY
) >"$p/final-release.log" 2>&1
status=$?
echo "$status" >"$p/final-release.status"
echo "$status" >"$p/package.status"
exit "$status"
