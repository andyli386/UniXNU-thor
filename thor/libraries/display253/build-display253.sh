#!/bin/bash
# Build the display library that the v253 kernel puts into backboardd (display253.c).
# It needs libSystem, libobjc and CoreFoundation.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ../../runtime
name=libpong-display-v253.dylib
output=../../runtime/$name
tmp="$(mktemp -d .link.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT
xcrun --sdk iphoneos clang -target arm64-apple-ios18.0 -Os -dynamiclib -Wall -Wextra -Werror \
  -Wl,-no_fixup_chains -install_name /pong/$name \
  display253.c -lobjc -framework CoreFoundation -o "$tmp/$name"
codesign --force --sign - --pagesize 4096 "$tmp/$name"
codesign --verify --strict "$tmp/$name"
test "$(xcrun lipo -archs "$tmp/$name")" = arm64
# Every library this one loads must be named exactly as Apple's own binaries of this system name it
# (otool -L of /usr/libexec/backboardd: /usr/lib/libobjc.A.dylib, /usr/lib/libSystem.B.dylib,
# /System/Library/Frameworks/CoreFoundation.framework/CoreFoundation).
load=$(otool -L "$tmp/$name" | tail -n +2 | awk '{print $1}' | sort)
while read -r one; do
  case "$one" in
    /pong/*) continue ;;
    /usr/lib/libSystem.B.dylib) ;;
    /usr/lib/libobjc.A.dylib) ;;
    /System/Library/Frameworks/CoreFoundation.framework/CoreFoundation) ;;
    *) echo "unexpected dependency: $one" >&2; exit 1 ;;
  esac
done <<< "$load"
mv "$tmp/$name" "$output"
shasum -a 256 "$output"
wc -c < "$output"
otool -L "$output"
