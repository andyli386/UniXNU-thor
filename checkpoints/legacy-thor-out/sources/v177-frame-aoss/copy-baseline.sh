set -euo pipefail
cd /__THOR_ARCHIVE__/THOR_OUT
out="$PWD/v177-frame-aoss"
old="$PWD/v176-switcher-guard"
for name in device build-tree patches v158-patches v159-patches v160-patches v161-patches v162-patches v163-patches v164-patches v166-patches v167-patches v168-patches v169-patches v170-patches v171-patches v172-patches v173-patches v174-patches v175-patches v176-patches runtime; do
    cp -cRpP "$old/$name" "$out/$name"
done
for name in thor-v157-stage-patches.py thor-v158-stage-patches.py thor-v159-stage-patches.py thor-v160-stage-patches.py thor-v161-stage-patches.py thor-v162-stage-patches.py thor-v163-stage-patches.py thor-gpu.defconfig verify-copyinstr-v156.py verify-gpu-prep-v156.py restore-times-v161.py kernel-markers.txt; do
    cp -p "$old/$name" "$out/$name"
done
for name in drivers patches/xnu; do
    test -L "$out/build-tree/$name"
    unlink "$out/build-tree/$name"
done
touch "$out/baseline-copy.ready"
