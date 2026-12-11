#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
test -f "$out/isolation.ready"
test ! -e "$out/build-in-progress"
py=/opt/homebrew/bin/python3.13
"$py" -I "$out/thor-v164-stage-patches.py" --prepare
"$py" -I - "$out" <<'PY'
import json
from pathlib import Path
import sys

out = Path(sys.argv[1])
script = out / 'device/scripts/build-xnu-ipados18.sh'
body = script.read_text()
anchor = 'python3 "$ROOT/../thor-v163-stage-patches.py" xnu\n'
hook = """if [ -s "$ROOT/../source-times-v161.json" ]; then
  python3 "$ROOT/../restore-times-v161.py" "$ROOT"
fi
if [ -s "$ROOT/../v164-patches/sources.json" ]; then
  python3 "$ROOT/../thor-v164-stage-patches.py" xnu
fi
"""
if body.count(anchor) != 1:
    raise SystemExit('Missing known v163 build hook')
plan = json.loads((out / 'v164-patches/plan.json').read_text())
if plan.get('xnu') and hook not in body:
    script.write_text(body.replace(anchor, anchor + hook))
if not plan.get('adreno') or not plan.get('power'):
    raise SystemExit('Expected GPU and PAS diagnostics')
marker_file = out / 'kernel-markers.txt'
markers = marker_file.read_text().splitlines()
new_markers = (out / 'v164-patches/markers.txt').read_text().splitlines()
if len(new_markers) < 2 or any(not m or 'V164' not in m for m in new_markers):
    raise SystemExit('Expected v164 linked component markers')
marker_file.write_text('\n'.join(dict.fromkeys(markers + new_markers)) + '\n')
PY
