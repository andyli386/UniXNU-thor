#!/bin/bash
# Build the keyboard's width and the list of its keyboards that the v267 kernel puts into every application and into SpringBoard (kbdwidth267.c):
# (v262) the container of the system keyboard as wide as the screen (UIKit gives it the width of the device's class, 414
# points, where the panel is 480 wide); (v267) SpringBoard makes the lists of keyboards name the Pinyin layout
# that this system has.  It needs libSystem, libobjc and CoreFoundation (the preferences).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ../../runtime
name=libpong-kbdwidth-v267.dylib
output=../../runtime/$name
tmp="$(mktemp -d .link.XXXXXX)"
trap 'rm -rf "$tmp"' EXIT
xcrun --sdk iphoneos clang -target arm64-apple-ios18.0 -Os -dynamiclib -Wall -Wextra -Werror \
  -Wl,-no_fixup_chains -install_name /pong/$name \
  -fno-autolink kbdwidth267.c dock.m -lobjc -framework CoreFoundation -o "$tmp/$name"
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
    /System/Library/Frameworks/CoreFoundation.framework/CoreFoundation) ;;
    *) echo "unexpected dependency: $one" >&2; exit 1 ;;
  esac
done <<< "$load"
mv "$tmp/$name" "$output"
shasum -a 256 "$output"
wc -c < "$output"
otool -L "$output"
