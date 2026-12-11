#!/bin/bash
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d "$src/../recovery-v203-display-$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")
printf 'Evidence directory: %s\n' "$out"
cp "$src"/{capture-readonly.sh,capture-reconnect.py,freeze-evidence.py,read-stall-events.py} "$out/"
cd "$out"
/bin/bash capture-readonly.sh
/opt/homebrew/bin/python3.13 -B freeze-evidence.py "$out" > freeze-evidence.json
