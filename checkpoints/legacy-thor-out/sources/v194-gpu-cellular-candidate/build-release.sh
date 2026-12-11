#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
cd "$out"
export PATH=/opt/homebrew/bin:/usr/local/bin:$PATH
py=/opt/homebrew/bin/python3.13
test -f rewind.ready
test ! -f pack.ready
test ! -f boot-thor-unixnu-v187-cellular.img
test ! -f release-v187.json
"$py" - <<'PY'
from pathlib import Path
import hashlib, json
p=Path('v187-patches')
components=json.loads((p/'device.json').read_text())
revs=json.loads((p/'source-commits.json').read_text())
if not revs or not components and not (p/'xnu.json').exists():
    raise SystemExit('The v187 release has no staged source update.')
for relative, sha in components.items():
    path=Path('device')/relative
    if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
        raise SystemExit(f'Staged source mismatch: {relative}')
if not (p/'markers.txt').read_text().strip():
    raise SystemExit('Missing linkage checks for new components.')
for line in revs.values():
    if not isinstance(line,str) or len(line)!=40:
        raise SystemExit('Expected a pinned source commit.')
PY
touch v187-patches/inputs.ready
set +e
(
 set -e
 ./run-v187.sh
 "$py" -I finish-package.py
) > build-v187.log 2>&1
rc=$?
echo "$rc" > build-v187.status
exit "$rc"
