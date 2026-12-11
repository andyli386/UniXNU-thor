#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/.."
bash prepare/clone.sh
base=../v208-software-display
old=../v206-optimized
donor=../v207-shutdown-trial-build
power=device/drivers/PongPower
for name in PongPlatformResources.cpp QcomSmem.c QcomSmem.h ThorPas4Kernel.inc; do
    cmp "$base/$power/$name" "$old/$power/$name"
    cmp "$base/$power/$name" "$power/$name"
done
[[ ! -e "$power/ThorPasProbe.h" && ! -e "$old/$power/ThorPasProbe.h" ]]
while read -r digest name; do
    [[ $(shasum -a 256 "$name" | awk '{print $1}') == "$digest" ]]
    cp -p "$name" prepare/
    git apply --no-index --exclude='device/drivers/PongPower/README.md' --check "$name"
    git apply --no-index --exclude='device/drivers/PongPower/README.md' "$name"
done <<'PATCHES'
eaaf274b4de8ce307a975648265e24b842a0e584ba9490232396734233504c9d ../v206-cellular/0002-cape-optional-provider-owned-pas-probe.patch
07154579a82f9f2023813e735f811206fdaee649efa76bfda5fe13dbf1558d00 ../v206-cellular/0003-gate-graceful-stop-on-observed-ready.patch
e5c9270589361d50fb8c8962f4a311a2a5c4dcc5b22d4d7f07b38bb71a915f77 ../v207-cellular-shutdown/0001-cape-owned-shutdown-retry.patch
PATCHES
for name in PongPlatformResources.cpp QcomSmem.c QcomSmem.h ThorPas4Kernel.inc ThorPasProbe.h; do
    cmp "$donor/$power/$name" "$power/$name"
done
cmp "$base/$power/README.md" "$power/README.md"
p=../v208-cellular-glink/0001-observe-mss-glink.patch
[[ $(shasum -a 256 "$p" | awk '{print $1}') == 9c5c310882b02d64989b8c04a291da97aab2494fb1c71d5083169839b1b60905 ]]
cp -p "$p" prepare/
git apply --no-index --check "$p"
git apply --no-index "$p"
for name in QcomSmem.c QcomSmem.h ThorPas4Kernel.inc ThorMssGlinkObserve.inc; do
    cmp "../v208-cellular-glink/$power/$name" "$power/$name"
done
rm -f build-tree/build/pong-power/{libPongPower.a,PongPlatformResources.o,QcomSmem.o}
./build-kernel.sh final
cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/
