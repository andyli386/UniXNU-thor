#!/bin/zsh
set -euo pipefail
image="${0:A:h}/boot-thor-unixnu-v197-worker-wait.img"
expected="e25542e83d2dbd3f6d4c5e5a865543f001c145c8ae1e1beff0d0de907abc1677"
actual=$(shasum -a 256 "$image" | awk '{print $1}')
[[ "$actual" == "$expected" ]] || { print -u2 "image SHA256 mismatch"; exit 1; }
fastboot=/opt/homebrew/bin/fastboot
devices=(${(f)"$("$fastboot" devices)"})
(( ${#devices} > 0 )) || { print -u2 "no fastboot device; no boot attempted"; exit 2; }
serial=${THOR_FASTBOOT_SERIAL:-${devices[1]%%[[:space:]]*}}
exec "$fastboot" -s "$serial" boot "$image"
