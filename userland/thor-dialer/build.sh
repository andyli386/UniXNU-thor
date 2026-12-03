#!/bin/bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
output=$1
mkdir -p "$output"
output=$(cd "$output" && pwd)
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
xcrun clang -fobjc-arc -framework Foundation "$here/test.m" -o "$stage/test-number"
"$stage/test-number"
app="$stage/Payload/ThorDialer.app"
mkdir -p "$app"
cp "$here/Info.plist" "$app/Info.plist"
xcrun --sdk iphoneos clang -target arm64-apple-ios18.0 -fobjc-arc -fblocks -Os -Wall -Wextra -Werror \
    -Wno-unused-parameter -framework Foundation -framework UIKit "$here/main.m" -o "$app/ThorDialer"
codesign --force --sign - "$app"
codesign --verify --strict --verbose "$app"
test "$(xcrun lipo -archs "$app/ThorDialer")" = arm64
(cd "$stage" && /usr/bin/zip -q -r "$stage/ThorDialer.ipa" Payload)
cp "$stage/ThorDialer.ipa" "$output/ThorDialer.ipa"
