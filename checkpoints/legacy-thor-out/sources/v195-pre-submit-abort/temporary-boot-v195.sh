#!/bin/zsh
set -euo pipefail
image="${0:A:h}/boot-thor-unixnu-v195-pre-submit-abort.img"
expected="dae497cc89e456a46b56e070704ed3443f86599be550b776a9f763c6e0ab1ef0"
actual=$(shasum -a 256 "$image" | awk '{print $1}')
[[ "$actual" == "$expected" ]] || { print -u2 "image SHA256 mismatch"; exit 1; }
fastboot=/opt/homebrew/bin/fastboot
devices=(${(f)"$("$fastboot" devices)"})
(( ${#devices} > 0 )) || { print -u2 "no fastboot device; no boot attempted"; exit 2; }
serial=${THOR_FASTBOOT_SERIAL:-${devices[1]%%[[:space:]]*}}
[[ -n "$serial" ]] || { print -u2 "no serial"; exit 2; }
product=$("$fastboot" -s "$serial" getvar product 2>&1 || true)
print -r -- "$product" | grep -Eq 'product:[[:space:]]*thor' || { print -u2 "fastboot product is not thor"; exit 3; }
exec "$fastboot" -s "$serial" boot "$image"
