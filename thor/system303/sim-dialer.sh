#!/bin/bash
set -euo pipefail
r=$(mktemp -d work/v303-sim.XXXXXXXX)
src=src/UniXNU-thor/userland/thor-dialer
app="$PWD/$r/simulator/ThorDialer.app"
mkdir -p "$app"
cp "$src/Info.plist" "$app/Info.plist"
xcrun --sdk iphonesimulator clang -target arm64-apple-ios18.0-simulator -fobjc-arc -fblocks -Os -Wall -Wextra -Werror -Wno-unused-parameter -framework Foundation -framework UIKit "$src/main.m" -o "$app/ThorDialer"
codesign --force --sign - "$app"
codesign --verify --strict "$app"
xcrun simctl list -j devicetypes > "$r/simulator/types.json"
type=$(python3.13 -c 'import sys,json;print(next(d["identifier"] for d in json.load(open(sys.argv[1]))["devicetypes"] if d["name"]=="iPhone 18 Pro"))' "$r/simulator/types.json")
sim=$(xcrun simctl create "Thor v303 dialer test" "$type" com.apple.CoreSimulator.SimRuntime.iOS-27-0)
echo "$sim" > "$r/simulator/udid"
cleanup() { xcrun simctl shutdown "$sim" >/dev/null 2>&1 || true; xcrun simctl delete "$sim"; }
trap cleanup EXIT
xcrun simctl boot "$sim"
xcrun simctl bootstatus "$sim" -b > "$r/simulator/boot.log"
xcrun simctl install "$sim" "$app"
id=org.unixnu.thor.dialer
path=$(xcrun simctl get_app_container "$sim" "$id" app)
test "$(plutil -extract CFBundleDisplayName raw -o - "$path/Info.plist")" = '拨号'
xcrun simctl launch "$sim" "$id"
sleep 3
xcrun simctl spawn "$sim" launchctl list | rg "UIKitApplication:$id"
python3.13 -I src/UniXNU-thor/thor/tests/settings-entry/run.py "$sim" "$r/settings"
echo "Records in $r"
