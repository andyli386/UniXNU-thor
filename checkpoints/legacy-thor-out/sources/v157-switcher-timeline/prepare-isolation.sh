#!/bin/bash
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_LEGACY
out="$base/thor-out/v157-switcher-timeline"
old="$base/thor-out/v112-app-present"
cp -cRpP "$old/device" "$out/device"
cp -cRpP "$old/build-tree" "$out/build-tree"
for path in drivers patches/xnu; do
  test -L "$out/build-tree/$path"
  unlink "$out/build-tree/$path"
done
test -L "$out/device/scripts/build-xnu-ipados18.sh"
cp -pL "$out/device/scripts/build-xnu-ipados18.sh" "$out/build-script-v156.sh"
unlink "$out/device/scripts/build-xnu-ipados18.sh"
cp -p "$out/build-script-v156.sh" "$out/device/scripts/build-xnu-ipados18.sh"
mkdir "$out/kernel" "$out/patches" "$out/runtime"
cp -p "$base/thor-out/v156-switcher-cellular/runtime/libpong-ui.dylib" "$out/runtime/libpong-ui.dylib"
cmp "$base/thor-out/v156-switcher-cellular/runtime/libpong-ui.dylib" "$out/runtime/libpong-ui.dylib"
/usr/bin/codesign --verify --strict "$out/runtime/libpong-ui.dylib"
/usr/bin/codesign --verify --strict "$base/thor-out/v151-balanced-rows/runtime/thor-apps-install"
touch "$out/isolation.ready"
df -h "$out"
printf 'v157 isolated build tree ready\n'
