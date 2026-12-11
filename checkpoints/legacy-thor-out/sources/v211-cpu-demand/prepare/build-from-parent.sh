#!/bin/bash
# Build from the pinned v210 work tree into a fresh v211 release directory.
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
test ! -e build-tree
bash prepare/clone.sh >prepare/clone.log
test ! -L device/drivers/ArmCpu
builder=device/scripts/build-pong-armcpu-macos.py
test -L "$builder"
source_script=$(readlink "$builder")
test -f "$source_script"
unlink "$builder"
cp -p "$source_script" "$builder"
patch_path="$PWD/prepare/cpu-policy.patch"
( cd device && patch -s -p1 -i "$patch_path" )
python3.13 -B prepare/test-policy.py >prepare/test-policy.txt
( bash build-kernel.sh final &&
    cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/ ) >prepare/build.log 2>&1 || { status=$?; echo "$status" >prepare/build.status; exit "$status"; }
echo 0 >prepare/build.status
python3.13 -I prepare/audit-driver-objects.py >prepare/compiled-object-audit.json
python3.13 -I package-v211.py package >packaging.json
python3.13 -I package-v211.py verify >verification.json
python3.13 -I package-v211.py replay >replayed.json
cmp packaging.json verification.json
cmp packaging.json replayed.json
