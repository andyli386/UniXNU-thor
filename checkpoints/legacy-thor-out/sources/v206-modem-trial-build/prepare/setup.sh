#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")/.." && pwd)
base="$(dirname "$out")/v206-optimized"
for n in device build-tree runtime; do
    test ! -e "$out/$n"
    cp -cRp "$base/$n" "$out/$n"
done
cp -p "$base/build-kernel.sh" "$base/thor-gpu.defconfig" "$out/"
for p in "$out/build-tree/drivers" "$out/build-tree/patches/xnu"; do
    target=$(readlink "$p")
    [[ "$target" == "$base/"* ]]
    rm "$p"; ln -s "$out/${target#"$base/"}" "$p"
done
sed 's/v205-software-display/v206-optimized/' "$base/prepare/relocate.py" > "$out/prepare/relocate.py"
/opt/homebrew/bin/python3.13 "$out/prepare/relocate.py"
cd "$out"
patch="$out/../v206-cellular/0002-cape-optional-provider-owned-pas-probe.patch"
test "$(shasum -a 256 "$patch" | awk '{print $1}')" = eaaf274b4de8ce307a975648265e24b842a0e584ba9490232396734233504c9d
cmp "$base/device/drivers/PongPower/PongPlatformResources.cpp" "$out/device/drivers/PongPower/PongPlatformResources.cpp"
base_readme=../v206-cellular/device/drivers/PongPower/README.md
cmp -s device/drivers/PongPower/README.md "$base_readme" || cp "$base_readme" device/drivers/PongPower/README.md
git apply --no-index --check "$patch"
git apply --no-index "$patch"
rm -f build-tree/build/pong-power/{libPongPower.a,QcomSmem.o,PongPlatformResources.o}
date > prepare/ready.ok
./build-kernel.sh final
