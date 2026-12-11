#!/bin/bash
set -eu
cd /__THOR_ARCHIVE__/THOR_OUT
if [ "$#" -gt 1 ]; then exit 64; fi
if [ "$#" = 1 ]; then
  candidates=("$1")
else
  newest=$(/opt/homebrew/bin/python3.13 - <<'PY'
import pathlib,json
root=pathlib.Path('.')
for p in sorted(root.glob('recovery-v210-app-*'),reverse=True):
 if p.name<'recovery-v210-app-20261124T030909Z':break
 if not (p/'capture.status').is_file() or not (p/'manifest.json').is_file() or not (p/'freeze-evidence.json').is_file():continue
 d=json.loads((p/'manifest.json').read_bytes())
 if (p/'capture.status').read_text().strip()=='0' and d.get('verified_zero_writes') and int(d['volumes']['Data']['xid'])>72646:
  print(p);break
PY
)
  [ -n "$newest" ] || exit 2
  candidates=("$newest")
fi
c="${candidates[0]}"
test -f "$c/freeze-evidence.json"
/opt/homebrew/bin/python3.13 -B v217-gpu-work/intake.py "$c" >v217-gpu-work/intake.log
/opt/homebrew/bin/python3.13 -B v217-gpu-work/audit.py >v217-gpu-work/audit.log
echo "$c" >v217-gpu-work/capture.txt
