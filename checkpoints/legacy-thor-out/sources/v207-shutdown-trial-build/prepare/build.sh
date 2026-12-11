#!/bin/bash
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")/.."
out=$PWD
base=$(cd ../v206-modem-trial-build && pwd -P)
for f in device runtime build-tree; do cp -cRp "$base/$f" ./; done
cp -p "$base/build-kernel.sh" "$base/thor-gpu.defconfig" ./
for p in build-tree/drivers build-tree/patches/xnu; do
    target=$(readlink "$p")
    [[ "$target" == "$base/"* ]]
    rm "$p"
    ln -s "$out/${target#"$base/"}" "$p"
done
sed 's/v206-optimized/v206-modem-trial-build/g' "$base/prepare/relocate.py" > prepare/relocate.py
/opt/homebrew/bin/python3.13 prepare/relocate.py
p="$out/../v207-cellular-shutdown/0001-cape-owned-shutdown-retry.patch"
[[ "$(shasum -a 256 "$p" | awk '{print $1}')" == e5c9270589361d50fb8c8962f4a311a2a5c4dcc5b22d4d7f07b38bb71a915f77 ]]
git apply --no-index --check "$p"
git apply --no-index "$p"
for f in ThorPas4Kernel.inc ThorPasProbe.h; do
    cmp "device/drivers/PongPower/$f" "../v207-cellular-shutdown/device/drivers/PongPower/$f"
done
rm -f build-tree/build/pong-power/{libPongPower.a,PongPlatformResources.o}
./build-kernel.sh final
cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/
