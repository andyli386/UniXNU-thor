#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
base=$(cd ../v208-modem-trial-build && pwd -P)
out=$(pwd -P)
for n in device build-tree runtime; do
    test ! -e "$out/$n"
    cp -cRp "$base/$n" "$out/$n"
done
cp -p "$base/build-kernel.sh" "$base/thor-gpu.defconfig" "$out/"
for p in "$out/build-tree/drivers" "$out/build-tree/patches/xnu"; do
    target=$(readlink "$p")
    [[ "$target" == "$base/"* ]]
    rm "$p"
    ln -s "$out/${target#"$base/"}" "$p"
done
sed 's/v208-software-display/v208-modem-trial-build/g' "$base/prepare/relocate.py" >prepare/relocate.py
/opt/homebrew/bin/python3.13 -I prepare/relocate.py
p=../v209-cellular-version/0001-negotiate-owned-mss-version.patch
[[ $(shasum -a 256 "$p" | awk '{print $1}') == bfe7e3078278fd81fabd950c2e8d67b40fcd9cef5c2f2c9a6acaefe7c7e955a9 ]]
cp -p "$p" prepare/
git apply --no-index --check "$p"
git apply --no-index "$p"
for n in QcomSmem.c QcomSmem.h ThorMssVersion.h ThorMssVersionKernel.inc ThorPas4Kernel.inc; do
   cmp "../v209-cellular-version/device/drivers/PongPower/$n" "device/drivers/PongPower/$n"
done
rm -f build-tree/build/pong-power/{libPongPower.a,PongPlatformResources.o,QcomSmem.o}
./build-kernel.sh final
cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/
