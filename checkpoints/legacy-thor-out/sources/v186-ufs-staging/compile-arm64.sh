#!/bin/bash
set -euo pipefail
base=/__THOR_ARCHIVE__/THOR_OUT
cd "$base/v186-ufs-staging"
source="$base/v185-cellular"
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
  -c ../../thor-v186-commits/NativeUfs/PongUfsTransport.cpp -o PongUfsTransport.o
nm -g PongUfsTransport.o | grep " T _pong_thor_modem_load_firmware"
strings PongUfsTransport.o | grep -F "THOR MODEM FW V186:"
nm -g PongUfsTransport.o | grep ' T _pong_thor_modem_fw_preflight'
strings PongUfsTransport.o | grep -F 'THOR MODEM FW V182:'
