#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
p=v225-unified/prepare
w=v225-pack-work
python3.13 -IB "$w/record-evidence.py"
python3.13 -IB "$p/audit-driver-objects.py" >"$p/compiled-object-audit.json"
python3.13 -IB "$p/record-source.py"
