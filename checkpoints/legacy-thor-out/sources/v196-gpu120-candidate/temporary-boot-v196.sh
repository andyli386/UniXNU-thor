#!/bin/zsh
set -euo pipefail
image="${0:A:h}/boot-thor-unixnu-v196-gpu120.img"
expected="5d9f04eb319ff1483b712f86686da5195f2ebdd06bd5e85774aa7ebd550182e3"
actual=$(shasum -a 256 "$image" | awk '{print $1}')
[[ "$actual" == "$expected" ]] || { print -u2 "image SHA256 mismatch"; exit 1; }
fastboot=/opt/homebrew/bin/fastboot
devices=(${(f)"$("$fastboot" devices)"})
(( ${#devices} > 0 )) || { print -u2 "no fastboot device; no boot attempted"; exit 2; }
serial=${THOR_FASTBOOT_SERIAL:-${devices[1]%%[[:space:]]*}}
exec "$fastboot" -s "$serial" boot "$image"
