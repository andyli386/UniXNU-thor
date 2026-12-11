#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")/.." && pwd)
base="$(dirname "$out")/v218-unified"
for n in device build-tree runtime; do
    test ! -e "$out/$n"
    cp -cRp "$base/$n" "$out/$n"
done
cp -p "$base/build-kernel.sh" "$base/thor-gpu.defconfig" "$base/verify-channel-receipt.py" "$base/read-witness.py" "$out/"
for p in "$out/build-tree/drivers" "$out/build-tree/patches/xnu"; do
    target=$(readlink "$p")
    [[ "$target" == "$base/"* ]]
    rm "$p"
    ln -s "$out/${target#"$base/"}" "$p"
done
/opt/homebrew/bin/python3.13 "$out/prepare/relocate.py"
test -d "$out/device/drivers/ArmCpu" && test ! -L "$out/device/drivers/ArmCpu"
date > "$out/prepare/ready.ok"
