#!/bin/bash
# Inactive historical transcript. It assumes a legacy partition layout.
echo "Archived device script, not an installation entry point" >&2
exit 64
# v248, 2026-11-28: v247 is on the phone (its first boot panicked at 43.6 s, the second reached the system).  Waits (48 h) for fastboot, takes the logs of those boots
# read-only (v247-intake/collect-full.sh v247: about 4 minutes, back to fastboot), then installs v248 in one TWRP
# session without another dump (--logs-done), and arms the log collector of the v248 boot.  It only lives while
# the Claude Code session is open.  Log: collect-then-install.log
set -uo pipefail
out=/__THOR_ARCHIVE__/THOR_OUT
intake=$out/v248-intake
fb=/__THOR_ARCHIVE__/PROJECTS/thor-unixnu1029/.tools/pt34/platform-tools/fastboot
image=/__THOR_ARCHIVE__/PROJECTS/thor/images/v248-unified/boot-thor-unixnu-v248-unified.img
sha=bd87ca7c1cd5a5196b4c921765aa3b6db72381616aa7a6185f61884fed5635b2
log=$intake/collect-then-install.log
note() { echo "$(date '+%F %T') $*" >> "$log"; }
note "ARMED: collect v247, then install v248"
deadline=$(( $(date +%s) + 48 * 3600 ))
while [ "$(date +%s)" -lt "$deadline" ]; do
  "$fb" devices 2>/dev/null | grep -q "^THOR_SERIAL_NOT_SET" && break
  sleep 2
done
"$fb" devices 2>/dev/null | grep -q "^THOR_SERIAL_NOT_SET" || { note "END timeout-no-phone"; exit 3; }
note "SEEN: collecting the v247 boot"
/bin/bash "$out/v247-intake/collect-full.sh" v247 >> "$intake/collect-v247.out" 2>&1
note "COLLECT rc=$? $(tail -1 "$out/v247-intake/collect-full.log" | cut -c1-200)"
# The phone is back in fastboot now (or in TWRP when the link dropped: then nothing is installed).
state=$(/opt/homebrew/bin/adb -s THOR_SERIAL_NOT_SET get-state 2>/dev/null || true)
if [ "$state" = recovery ]; then
  /opt/homebrew/bin/adb -s THOR_SERIAL_NOT_SET reboot bootloader >/dev/null 2>&1 || true
  present=""
  for ((i = 0; i < 45; i++)); do "$fb" devices 2>/dev/null | grep -q "^THOR_SERIAL_NOT_SET" && present=1; [ -z "$present" ] || break; sleep 2; done
  [ -n "$present" ] || { note "END not-back-in-fastboot after the collection; nothing installed"; exit 5; }
fi
[ "$(shasum -a 256 "$image" | cut -d' ' -f1)" = "$sha" ] || { note "END the v248 image is not the verified one; nothing installed"; exit 6; }
note "INSTALLING v248 (the logs were just taken)"
/bin/bash "$intake/install-image.sh" "$image" "$sha" --logs-done >> "$intake/install.out" 2>&1
rc=$?
note "INSTALL rc=$rc $(tail -3 "$intake/install.out" | tr '\n' ' ' | cut -c1-300)"
[ "$rc" = 0 ] || exit 4
gone=""
for ((i = 0; i < 90; i++)); do
  "$fb" devices 2>/dev/null | grep -q "^THOR_SERIAL_NOT_SET" || { gone=1; break; }
  sleep 2
done
[ -n "$gone" ] || { note "END still-in-fastboot-after-the-reboot-command (collector not armed)"; exit 7; }
note "the phone left fastboot; arming the v248 log collector"
exec /bin/bash "$intake/auto-collect.sh"
