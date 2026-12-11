#!/bin/bash
set -euo pipefail
out=$(cd "$(dirname "$0")/.." && pwd)
base="$(dirname "$out")/v205-software-display"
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
sed 's/v204-freeze-repair-final/v205-software-display/' "$base/prepare/relocate.py" > "$out/prepare/relocate.py"
/opt/homebrew/bin/python3.13 "$out/prepare/relocate.py"
date > "$out/prepare/ready.ok"
