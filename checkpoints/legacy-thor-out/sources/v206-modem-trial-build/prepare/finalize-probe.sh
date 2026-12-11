#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
for i in {1..180}; do [[ -e setup-build.status ]] && break; sleep 2; done
[[ $(cat setup-build.status) == 0 ]]
p="$PWD/../v206-cellular/0003-gate-graceful-stop-on-observed-ready.patch"
test "$(shasum -a 256 "$p" | awk '{print $1}')" = 07154579a82f9f2023813e735f811206fdaee649efa76bfda5fe13dbf1558d00
git apply --no-index --check "$p"; git apply --no-index "$p"
for f in ThorPas4Kernel.inc ThorPasProbe.h QcomSmem.c QcomSmem.h PongPlatformResources.cpp; do
 cmp "device/drivers/PongPower/$f" "../v206-cellular/probe/device/drivers/PongPower/$f"
done
rm -f build-tree/build/pong-power/{libPongPower.a,PongPlatformResources.o,QcomSmem.o}
./build-kernel.sh final
cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/
