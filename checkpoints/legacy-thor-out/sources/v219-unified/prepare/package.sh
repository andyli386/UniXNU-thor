#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/.."
test -s kernel/kernel-ipados18-thor.macho
test "$(cat prepare/build.status)" = 0
python3.13 -IB prepare/audit-driver-objects.py >prepare/compiled-object-audit.json
python3.13 -IB prepare/record-source.py
for action in package verify replay; do
    python3.13 -IB package-v219.py "$action" > "prepare/unified-$action.json"
done
cmp prepare/unified-package.json prepare/unified-verify.json
cmp prepare/unified-package.json prepare/unified-replay.json
echo verified >prepare/release.ok
