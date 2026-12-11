#!/bin/bash
set -eu
cd /__THOR_ARCHIVE__/THOR_OUT
fb=/__THOR_ARCHIVE__/THOR_ROOT-unixnu1029/.tools/pt34/platform-tools/fastboot
ad=/opt/homebrew/bin/adb
ram=recovery-ram-trial/thor-twrp-ram-only-candidate.img
test "$(shasum -a 256 "$ram" | awk '{print $1}')" = 6dc604e4ce75fdae3ab89c6b9c453d51d7253dbdc237c0c41adb4cd06179ccd0
if ! test "$("$ad" -s THOR_SERIAL_NOT_SET get-state 2>/dev/null || true)" = recovery; then
  var=$("$fb" -s THOR_SERIAL_NOT_SET getvar product 2>&1); echo "$var"; echo "$var" | grep -q 'product: thor'
  "$fb" -s THOR_SERIAL_NOT_SET boot "$ram"
fi
for ((i=0;i<65;i++)); do
  test "$("$ad" -s THOR_SERIAL_NOT_SET get-state 2>/dev/null || true)" != recovery || break
  sleep 1
done
/bin/bash v226-history-work/capture-history.sh
