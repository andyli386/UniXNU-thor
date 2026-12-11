#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")" && pwd)
test -f "$out/core/build.ready"
test ! -e "$out/build-in-progress"
py=/opt/homebrew/bin/python3.13
"$py" -I "$out/thor-v163-stage-patches.py" --prepare
"$py" -I "$out/rebase-derived-v163.py"
"$py" -I - "$out" <<'PY'
import json
from pathlib import Path
import sys

out = Path(sys.argv[1])
script = out / 'device/scripts/build-xnu-ipados18.sh'
body = script.read_text()
anchor = 'python3 "$ROOT/../thor-v162-stage-patches.py" xnu\n'
hook = """if [ -s "$ROOT/../source-times-v161.json" ]; then
  python3 "$ROOT/../restore-times-v161.py" "$ROOT"
fi
python3 "$ROOT/../thor-v163-stage-patches.py" xnu
"""
if body.count(anchor) != 1:
    raise SystemExit('Missing known v162 build hook')
if hook not in body:
    script.write_text(body.replace(anchor, anchor + hook))

required = ['PONG GPU WAIT V163:', 'THOR DPU V163 PP_DONE:', 'THOR PAS4 V163: phase=support']
plan = json.loads((out / 'v163-patches/plan.json').read_text())
if plan.get('ufs'):
    required += ['THOR MODEM FW V163: state=gpt-verified', 'mdt-and-piece-sizes-verified']
marker_file = out / 'kernel-markers.txt'
lines = marker_file.read_text().splitlines()
marker_file.write_text('\n'.join(dict.fromkeys(lines + required)) + '\n')
PY
