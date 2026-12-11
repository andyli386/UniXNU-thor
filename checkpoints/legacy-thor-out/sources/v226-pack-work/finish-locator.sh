#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
w=$(cd "$(dirname "$0")" && pwd -P)
r="$w/../v226-unified"
for i in $(seq 1 90); do [[ -e "$w/locator-qualify.status" ]] && break; sleep 1; done
test "$(cat "$w/locator-qualify.status")" = 0
cd "$r"
python3.13 -IB "$w/record-evidence.py"
python3.13 -IB prepare/record-source.py
python3.13 -IB "$w/provisional.py" > "$w/approved-locator.json"
python3.13 -IB "$w/exact-fat.py" "$w/approved-locator.json" > "$w/approved-locator-replay.log"
bash "$w/release.sh" "$w/approved-locator.json"
