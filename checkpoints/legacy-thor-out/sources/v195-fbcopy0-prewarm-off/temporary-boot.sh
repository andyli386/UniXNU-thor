#!/bin/zsh
set -euo pipefail
image="${0:A:h}/boot-thor-unixnu-v195-fbcopy0-prewarm-off.img"
expected="ae925e666b8c0e9fe2f7b7d2b8b17c995c44499047876d6824753f43858c5056"
actual=$(shasum -a 256 "$image" | awk '{print $1}')
[[ "$actual" == "$expected" ]] || { print -u2 "image SHA256 mismatch"; exit 1; }
fastboot="${FASTBOOT:-$(command -v fastboot || true)}"
[[ -x "$fastboot" ]] || { print -u2 "fastboot not found"; exit 2; }
devices=(${(f)"$("$fastboot" devices)"})
(( ${#devices} > 0 )) || { print -u2 "no fastboot device; no boot attempted"; exit 2; }
serial=${THOR_FASTBOOT_SERIAL:-${devices[1]%%[[:space:]]*}}
product=$("$fastboot" -s "$serial" getvar product 2>&1 || true)
print -r -- "$product" | grep -Eq 'product:[[:space:]]*thor' || { print -u2 "fastboot product is not thor"; exit 3; }
exec "$fastboot" -s "$serial" boot "$image"
