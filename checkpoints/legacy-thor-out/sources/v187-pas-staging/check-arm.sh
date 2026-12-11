#!/bin/bash
set -eu
cd /__THOR_ARCHIVE__/THOR_LEGACY
export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
tree="$PWD/thor-out/v186-cellular/build-tree"
framework="$tree/.cache/fakeroot/System/Library/Frameworks/Kernel.framework/Versions/A"
d="$PWD/thor-v187-commits/PongPower-PAS"
stg="$PWD/thor-out/v187-pas-staging"
sdk=$(xcrun --sdk iphoneos --show-sdk-path)
xcrun clang++ -target arm64-apple-ios18.0 -isysroot "$sdk" -mkernel -ffreestanding -fno-builtin -fno-stack-protector -mgeneral-regs-only -fblocks -O2 -DKERNEL=1 -DKERNEL_PRIVATE=1 -DXNU_KERNEL_PRIVATE=1 -DARM64_BOARD_CONFIG_PONG=1 -I"$framework/PrivateHeaders" -I"$framework/Headers" -I"$d" -Wno-deprecated-declarations -std=gnu++17 -fno-exceptions -fno-rtti -c "$d/PongPlatformResources.cpp" -o "$stg/PongPlatformResources.o" > "$stg/arm64.log" 2>&1
file "$stg/PongPlatformResources.o"
strings "$stg/PongPlatformResources.o" | rg 'THOR MODEM ICC V185|THOR MODEM AOSS V185|DDR V185'
