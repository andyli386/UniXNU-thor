#!/bin/bash
# Inactive historical transcript. It assumes a legacy partition layout.
echo "Archived device script, not an installation entry point" >&2
exit 64
# Capture only.  Waits (48 h) for Thor to appear in FASTBOOT, then runs collect-full.sh (tag v247): RAM-boots TWRP (nothing is flashed), dumps the log
# directories raw and read-only, returns the phone to fastboot and stops.  It only lives while the Claude Code
# session is open.
set -uo pipefail
out=/__THOR_ARCHIVE__/THOR_OUT
intake=$out/v247-intake
fb=/__THOR_ARCHIVE__/THOR_ROOT-unixnu1029/.tools/pt34/platform-tools/fastboot
log=$intake/auto-collect.log
if [ -f "$intake/auto-collect.pid" ] && kill -0 "$(cat "$intake/auto-collect.pid")" 2>/dev/null; then exit 1; fi
echo $$ > "$intake/auto-collect.pid"
echo "$(date '+%F %T') ARMED waiting for THOR_SERIAL_NOT_SET in fastboot (48 h)" >> "$log"
deadline=$(( $(date +%s) + 48 * 3600 ))
while [ "$(date +%s)" -lt "$deadline" ]; do
  "$fb" devices 2>/dev/null | grep -q "^THOR_SERIAL_NOT_SET" && break
  sleep 2
done
"$fb" devices 2>/dev/null | grep -q "^THOR_SERIAL_NOT_SET" || { echo "$(date '+%F %T') END timeout-no-phone" >> "$log"; exit 3; }
echo "$(date '+%F %T') SEEN" >> "$log"
exec /bin/bash "$intake/collect-full.sh" v247
