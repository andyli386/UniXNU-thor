#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/.."
bash prepare/clone.sh
p="$PWD/prepare/v210-target-exec.patch"
[[ $(shasum -a 256 "$p" | awk '{print $1}') == 562519172859660b311f1f85931604395f182997732cb6ab9a2687fc01cdc707 ]]
/opt/homebrew/bin/python3.13 -B ../v210-app-stall/stage.py "$PWD" >prepare/collector.json
(
 cd build-tree/.cache/xnu-work
 git apply --no-index --check "$p"
 git apply --no-index "$p"
)
rm -f build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/bsd/DEVELOPMENT/kern_exec.{o,o.json}
./build-kernel.sh final
cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/
