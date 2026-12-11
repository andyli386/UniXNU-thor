#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
w=$(cd "$(dirname "$0")" && pwd -P)
r="$w/../v226-unified"
cd "$r"
bash prepare/build.sh
python3.13 -IB "$w/independent-drivers.py" candidate >prepare/evidence/candidate-power-adreno.json
python3.13 -IB "$w/register-objects.py"
python3.13 -IB "$w/record-evidence.py"
python3.13 -IB prepare/audit-driver-objects.py >prepare/compiled-object-audit.json
python3.13 -IB prepare/record-source.py
python3.13 -IB "$w/provisional.py"
