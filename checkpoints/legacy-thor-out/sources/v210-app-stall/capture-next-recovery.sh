#!/bin/bash
set -euo pipefail
case "${1-}" in
  "") export THOR_APP_DIAGNOSTICS=0 ;;
  --with-app-diagnostics) export THOR_APP_DIAGNOSTICS=1 ;;
  *) echo 'usage: capture-next-recovery.sh [--with-app-diagnostics]' >&2; exit 64 ;;
esac
src=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d "$src/../recovery-v210-app-$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")
printf 'Evidence directory: %s\n' "$out"
cp "$src"/{capture-readonly.sh,capture-reconnect.py,freeze-evidence.py,read-stall-events.py,app_diagnostics.py} "$out/"
cd "$out"
/bin/bash capture-readonly.sh
/opt/homebrew/bin/python3.13 -B freeze-evidence.py "$out" > freeze-evidence.json
