#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
w=$(cd "$(dirname "$0")" && pwd -P)
r="$w/../v226-unified"
cd "$r"
test -s prepare/scope.json
test "$(cat prepare/build.status)" = 0
test ! -e boot-thor-unixnu-v226-unified.img
python3.13 -IB "$w/check-pinned-parent.py" >prepare/evidence/parent-files.log
approved=${1:?supply the successful provisional receipt path}
test -s "$approved"
export THOR_APPROVED_PROVISIONAL="$approved"
python3.13 -IB - <<'CHECK'
from pathlib import Path
import json,hashlib,os
expected=json.loads(Path(os.environ['THOR_APPROVED_PROVISIONAL']).read_bytes())
with Path('prepare/source-lock.json').open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==expected['source_lock_sha256']
assert expected['version']==226 and expected['filesystem_check']==0 and expected['chosen_selectors'].get('thor-adsp-pas1')==1
CHECK
bash prepare/package.sh
test "$(cat prepare/release.ok)" = verified
test -s boot-thor-unixnu-v226-unified.img
for receipt in prepare/unified-{package,verify,replay}.json; do
    cmp unified-verification.json "$receipt"
done
python3.13 -IB - <<'PY'
from pathlib import Path
import hashlib,json,os
r=Path.cwd()
m=json.loads((r/'unified-verification.json').read_bytes())
a=r/m['image']
with a.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
assert m['image_sha256']==sha and m['image_bytes']==a.stat().st_size
assert m['parent_sha256']=='8876526b5fe1f03209fd7ee6f91930512f31d7335b4d42e8a221efeb46fc338d'
expected=json.loads(Path(os.environ['THOR_APPROVED_PROVISIONAL']).read_bytes())
for key in ('image_sha256','kernel_uuid','source_lock_sha256','image_bytes','chosen_selectors','changed_fat_members','filesystem_check'):
    assert expected[key]==m[key],key
print(json.dumps(dict(image=str(a),version=m['version'],sha256=sha,bytes=m['image_bytes'],kernel_uuid=m['kernel_uuid'],source_lock=m['source_lock_sha256']),indent=2))
PY
echo 0 >prepare/package.status
echo 0 >prepare/final-release.status
chmod a-w boot-thor-unixnu-v226-unified.img unified-verification.json prepare/unified-package.json prepare/unified-verify.json prepare/unified-replay.json prepare/source-lock.json

