#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
out=$(cd "$(dirname "$0")" && pwd)
repo="$(dirname "$(dirname "$out")")/thor-v186-commits/PongPower"
baseline=3ee3028e3d2d84ef4909f765da9c785e9fdfbde1
revision=$1
py=/opt/homebrew/bin/python3.13
test "$revision" = "$(git -C "$repo" rev-parse "$revision^{commit}")"
test "$baseline" != "$revision" && git -C "$repo" merge-base --is-ancestor "$baseline" "$revision"
cd "$out"
"$py" -I v186-patches/stage-component.py PongPower "$repo" "$baseline" "$revision"
"$py" - <<'PY'
import hashlib,json
from pathlib import Path
p=Path('v186-patches')
s=json.loads((p/'source-commits.json').read_text())
assert set(s)=={'PongPower','UniXNU-thor-touch','NativeUfs'}
assert len(s['PongPower'])==40
x=json.loads((p/'xnu.json').read_text())
assert x['after'].get('bsd/dev/pong_fts.c')
for f,h in json.loads((p/'device.json').read_text()).items():
 assert hashlib.sha256((Path('device')/f).read_bytes()).hexdigest()==h,f
PY
touch v186-patches/inputs.ready
set +e
(
set -e
"$out/run-v186.sh"
"$py" -I "$out/finish-package.py"
) > "$out/build-v186.log" 2>&1
rc=$?
echo "$rc" > "$out/build-v186.status"
exit "$rc"
