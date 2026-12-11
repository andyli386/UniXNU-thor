#!/bin/bash
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_OUT
cd "$base/v205-ufs-poll"
source="$base/v204-freeze-repair-final"
headers="$source/build-tree/.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A"
sdk=$(xcrun --sdk iphoneos --show-sdk-path)
xcrun --sdk iphoneos clang++ -target arm64-apple-ios18.0 \
  -isysroot "$sdk" -mkernel -ffreestanding -fno-builtin -fno-exceptions -fno-rtti -fno-stack-check \
  -std=gnu++17 -fblocks -O2 -DKERNEL=1 -DKERNEL_PRIVATE=1 -DXNU_KERNEL_PRIVATE=1 \
  -DXNU_PONG_EARLY_TRACE=0 -DXNU_PONG_UFS_DATA=1 \
  "-I$source/device/drivers/NativeUfs" "-I$source/device/mac-build/storage-abi18/include" \
  "-I$source/build-tree/.cache/xnu-work/EXTERNAL_HEADERS" \
  "-I$headers/PrivateHeaders" "-I$headers/Headers" \
  -Wall -Wextra -Werror -Wno-deprecated-declarations -Wno-unused-parameter \
  -Wno-reorder-init-list -Wno-c99-designator -Wno-unnecessary-virtual-specifier \
  -c ./device/drivers/NativeUfs/PongUfsTransport.cpp -o PongUfsTransport.o
file PongUfsTransport.o
nm -um PongUfsTransport.o | rg '(_IODelay|_mach_absolute_time|_nanoseconds_to_absolutetime)$'
strings PongUfsTransport.o | rg '^THOR UFS POLL:'
