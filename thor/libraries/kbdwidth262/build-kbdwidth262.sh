#!/bin/bash
# Build the keyboard's width that the v262 kernel puts into every application and into SpringBoard (kbdwidth262.c):
# the container of the system keyboard as wide as the screen (UIKit gives it the width of the device's class, 414
# points, where the panel is 480 wide).
# It needs nothing but libSystem and libobjc.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ../../runtime
name=libpong-kbdwidth-v262.dylib
output=../../runtime/$name
tmp="$(mktemp -d .link.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT
xcrun --sdk iphoneos clang -target arm64-apple-ios18.0 -Os -dynamiclib -Wall -Wextra -Werror \
  -Wl,-no_fixup_chains -install_name /pong/$name \
  kbdwidth262.c -lobjc -o "$tmp/$name"
codesign --force --sign - --pagesize 4096 "$tmp/$name"
codesign --verify --strict "$tmp/$name"
test "$(xcrun lipo -archs "$tmp/$name")" = arm64
# Every library this one loads must be named exactly as Apple's own binaries of this system name it
# (otool -L of /usr/libexec/backboardd: /usr/lib/libobjc.A.dylib, /usr/lib/libSystem.B.dylib).
load=$(otool -L "$tmp/$name" | tail -n +2 | awk '{print $1}' | sort)
while read -r one; do
  case "$one" in
    /pong/*) continue ;;
    /usr/lib/libSystem.B.dylib) ;;
    /usr/lib/libobjc.A.dylib) ;;
    *) echo "unexpected dependency: $one" >&2; exit 1 ;;
  esac
done <<< "$load"
mv "$tmp/$name" "$output"
shasum -a 256 "$output"
wc -c < "$output"
otool -L "$output"
