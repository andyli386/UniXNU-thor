#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash prepare/clone.sh
out="$PWD"
patch="$out/../v207-present/0001-sample-photos-top-band.patch"
test "$(shasum -a 256 "$patch" | awk '{print $1}')" = 8fdeedee214b557d50419b75ba13614d9f87a995c97c11eb37c29b6677048b6c
cp "$patch" prepare/
cd build-tree/.cache/xnu-work
git apply --check "$patch"; git apply "$patch"
cmp iokit/Kernel/MiniIOMobileFramebuffer.cpp "$out/../v207-present/MiniIOMobileFramebuffer.cpp"
cmp osfmk/kern/task_policy.c "$out/../v207-present/task_policy.c"
cd "$out"
rm -f build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo
rm -f build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/osfmk/DEVELOPMENT/task_policy.o
./build-kernel.sh final
cp -p build-tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_PONG/mach.development.pong.unstripped kernel/
