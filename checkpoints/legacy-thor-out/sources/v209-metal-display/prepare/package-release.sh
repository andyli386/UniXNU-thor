#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
for i in {1..300}; do [[ -e prepare/build.status ]] && break; sleep 2; done
[[ $(cat prepare/build.status) == 0 ]]
py=/opt/homebrew/bin/python3.13
"$py" -I prepare/audit-driver-objects.py >prepare/compiled-object-audit.json
"$py" -B package-v209.py package >packaging.json
"$py" -B package-v209.py verify >verification.json
"$py" -B package-v209.py replay >replayed.json
cmp packaging.json verification.json
cmp replayed.json verification.json
