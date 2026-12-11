#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/.."
p=0001-observe-mss-glink.patch
old=9c5c310882b02d64989b8c04a291da97aab2494fb1c71d5083169839b1b60905
new=${1:?requires final verified patch SHA}
[[ "$new" != "$old" && $(cat final-build.status) == 0 ]]
[[ $(shasum -a 256 "prepare/$p" | awk '{print $1}') == "$old" ]]
[[ $(shasum -a 256 "../v208-cellular-glink/$p" | awk '{print $1}') == "$new" ]]
git apply --no-index --reverse --check "prepare/$p"
git apply --no-index --reverse "prepare/$p"
for f in QcomSmem.c QcomSmem.h ThorPas4Kernel.inc; do
    cmp "device/drivers/PongPower/$f" "../v207-shutdown-trial-build/device/drivers/PongPower/$f"
done
[[ ! -e device/drivers/PongPower/ThorMssGlinkObserve.inc ]]
cp -p "../v208-cellular-glink/$p" "prepare/$p"
git apply --no-index --check "prepare/$p"
git apply --no-index "prepare/$p"
for f in QcomSmem.c QcomSmem.h ThorPas4Kernel.inc ThorMssGlinkObserve.inc; do
    cmp "device/drivers/PongPower/$f" "../v208-cellular-glink/device/drivers/PongPower/$f"
done
rm -f build-tree/build/pong-power/{libPongPower.a,PongPlatformResources.o,QcomSmem.o}
./build-kernel.sh final
cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/
